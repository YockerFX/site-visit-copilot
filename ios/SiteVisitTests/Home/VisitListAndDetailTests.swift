import XCTest
@testable import SiteVisit

private final class StubVisitRepository: VisitRepository, @unchecked Sendable {
    var visitsToReturn: [VisitSummary] = []
    var briefToReturn: ObjectBrief?
    var shouldThrow = false

    func fetchVisits() async throws -> [VisitSummary] {
        if shouldThrow { throw URLError(.notConnectedToInternet) }
        return visitsToReturn
    }

    func fetchObjectBrief(visitId: String) async throws -> ObjectBrief {
        if shouldThrow { throw URLError(.notConnectedToInternet) }
        return briefToReturn ?? ObjectBrief(
            visitId: visitId,
            objectSummary: nil,
            jobDescription: "Heat Pump",
            jobTypes: [.heatPump],
            buildingType: nil,
            constructionYear: nil,
            eraLabel: nil,
            collectedNotes: [],
            priorRiskHints: [],
            pinnedPhotos: [],
            isFirstTechnicalVisit: true
        )
    }

    func updateVisitStatus(visitId: String, status: VisitStatus) async {}
}

private final class SpyChecklistService: ChecklistService, @unchecked Sendable {
    var persisted: [String: AuditChecklist] = [:]
    var fetchCount = 0
    var shouldFailFetch = false

    func fetchAndLockChecklist(for visit: VisitSummary) async throws -> AuditChecklist {
        fetchCount += 1
        if shouldFailFetch { throw URLError(.timedOut) }
        return AuditChecklist(
            id: visit.checklistId,
            visitId: visit.id,
            jobTypes: visit.jobTypes,
            templateName: "Heat Pump Visit",
            fetchedAt: Date(),
            zones: [
                ChecklistZone(
                    id: "z1",
                    title: "Heating",
                    order: 1,
                    slots: [
                        ChecklistSlot(
                            id: "s1", zoneId: "z1", title: "Outdoor Unit", prompt: "Photo", hint: nil,
                            kind: .photo, required: true, targetCategory: .outdoorUnitLocation,
                            factKeys: [], choices: [], unit: nil, status: .pending,
                            capturedPhotoIds: [], textAnswer: nil, selectedChoice: nil,
                            numericAnswer: nil, skipReason: nil
                        )
                    ]
                )
            ]
        )
    }

    func loadPersistedChecklist(visitId: String) async -> AuditChecklist? {
        persisted[visitId]
    }

    func saveChecklist(_ checklist: AuditChecklist) async throws {
        persisted[checklist.visitId] = checklist
    }
}

@MainActor
final class VisitListAndDetailTests: XCTestCase {
    private func makeVisit(
        id: String,
        address: String,
        isCurrent: Bool = false,
        status: VisitStatus = .notStarted
    ) -> VisitSummary {
        VisitSummary(
            id: id,
            title: address,
            streetAddress: address,
            postalCode: "86150",
            city: "Augsburg",
            homeownerName: nil,
            scheduledWindow: nil,
            isCurrentVisit: isCurrent,
            jobTypes: [.heatPump],
            jobDescription: "Heat pump evaluation",
            status: status,
            checklistId: "cl-\(id)",
            openFlagsCount: 0,
            pendingUploadCount: 0
        )
    }

    func testVisitListSortingAndErrorRecovery() async {
        let repo = StubVisitRepository()
        repo.visitsToReturn = [
            makeVisit(id: "done", address: "Z-Street 1", status: .submitted),
            makeVisit(id: "todo", address: "A-Street 2", status: .notStarted),
            makeVisit(id: "flag", address: "B-Street 3", status: .needsFollowUp),
            makeVisit(id: "now", address: "C-Street 4", isCurrent: true, status: .inProgress),
        ]

        let vm = VisitListViewModel(repository: repo)
        await vm.loadVisits()

        XCTAssertEqual(vm.visits.map(\.id), ["now", "flag", "todo", "done"])
        XCTAssertNil(vm.errorMessage)

        repo.shouldThrow = true
        await vm.refresh()
        XCTAssertNotNil(vm.errorMessage)

        repo.shouldThrow = false
        await vm.refresh()
        XCTAssertNil(vm.errorMessage)
    }

    func testReloadForNewSourceDropsOldVisitsAndShowsError() async {
        let mockRepo = StubVisitRepository()
        mockRepo.visitsToReturn = [makeVisit(id: "demo", address: "Lindenweg 7", isCurrent: true)]
        let liveRepo = StubVisitRepository()
        liveRepo.shouldThrow = true
        var useLive = false
        let vm = VisitListViewModel(repositoryProvider: { useLive ? liveRepo : mockRepo })
        await vm.loadVisits()
        XCTAssertEqual(vm.visits.map(\.id), ["demo"])

        // A plain refresh keeps the last good list (offline-first) ...
        useLive = true
        await vm.refresh()
        XCTAssertEqual(vm.visits.map(\.id), ["demo"])

        // ... but switching the backend must not show the old backend's visits.
        await vm.reloadForNewSource()
        XCTAssertTrue(vm.visits.isEmpty)
        XCTAssertNotNil(vm.errorMessage)
    }

    func testObjectDetailFirstVisitAndPersistentChecklistReuse() async {
        let visit = makeVisit(id: "v-first", address: "Sonnenallee 12")
        let repo = StubVisitRepository()
        let checklistService = SpyChecklistService()

        let vm1 = ObjectDetailViewModel(visit: visit, repository: repo, checklistService: checklistService)
        await vm1.load()

        XCTAssertEqual(vm1.brief?.hasCollectedData, false)
        XCTAssertTrue(vm1.canStartAudit)
        XCTAssertEqual(vm1.primaryButtonTitle, "Start Walkthrough")
        XCTAssertEqual(checklistService.fetchCount, 1)

        // Mutate persisted checklist to simulate existing progress
        var saved = checklistService.persisted[visit.id]!
        saved.zones[0].slots[0].status = .captured
        checklistService.persisted[visit.id] = saved

        // Second open reuses persisted checklist without remote fetch
        let vm2 = ObjectDetailViewModel(visit: visit, repository: repo, checklistService: checklistService)
        await vm2.load()

        XCTAssertEqual(checklistService.fetchCount, 1)
        XCTAssertEqual(vm2.primaryButtonTitle, "Continue Walkthrough")
    }

    func testObjectDetailChecklistFailureAndRetry() async {
        let visit = makeVisit(id: "v-fail", address: "Testweg 9")
        let repo = StubVisitRepository()
        let checklistService = SpyChecklistService()
        checklistService.shouldFailFetch = true

        let vm = ObjectDetailViewModel(visit: visit, repository: repo, checklistService: checklistService)
        await vm.load()

        XCTAssertFalse(vm.canStartAudit)
        XCTAssertNotNil(vm.errorMessage)

        checklistService.shouldFailFetch = false
        await vm.retryChecklistLoad()

        XCTAssertTrue(vm.canStartAudit)
        XCTAssertNil(vm.errorMessage)
    }
}
