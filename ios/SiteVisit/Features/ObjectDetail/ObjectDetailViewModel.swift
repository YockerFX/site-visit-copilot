import Foundation
import Observation

@MainActor
@Observable
final class ObjectDetailViewModel {
    let visit: VisitSummary
    private(set) var brief: ObjectBrief?
    private(set) var checklist: AuditChecklist?
    private(set) var isLoadingBrief = false
    private(set) var isLoadingChecklist = false
    private(set) var errorMessage: String?
    private(set) var lowStorageWarning: String?

    var canStartAudit: Bool { checklist != nil && !isLoadingChecklist }

    var hasExistingProgress: Bool {
        guard let checklist else { return false }
        return checklist.allSlots.contains { $0.status != .pending }
    }

    var primaryButtonTitle: String {
        hasExistingProgress ? "Resume House Audit" : "Start House Audit"
    }

    private let repository: VisitRepository
    private let checklistService: ChecklistService
    private let availableStorageBytesProvider: () -> Int64?

    init(
        visit: VisitSummary,
        repository: VisitRepository,
        checklistService: ChecklistService,
        availableStorageBytesProvider: @escaping () -> Int64? = { DeviceStorageCheck.availableBytes() }
    ) {
        self.visit = visit
        self.repository = repository
        self.checklistService = checklistService
        self.availableStorageBytesProvider = availableStorageBytesProvider
        refreshStorageWarning()
    }

    func refreshStorageWarning() {
        lowStorageWarning = DeviceStorageCheck.lowSpaceWarningMessage(
            availableBytes: availableStorageBytesProvider()
        )
    }

    func load() async {
        refreshStorageWarning()
        async let briefTask: Void = loadBrief()
        async let checklistTask: Void = loadOrFetchChecklist()
        _ = await (briefTask, checklistTask)
    }

    func retryChecklistLoad() async {
        await loadOrFetchChecklist()
    }

    private func loadBrief() async {
        isLoadingBrief = true
        defer { isLoadingBrief = false }

        do {
            brief = try await repository.fetchObjectBrief(visitId: visit.id)
        } catch {
            // Keep brief optional; job type and description from VisitSummary remain visible.
            brief = ObjectBrief(
                visitId: visit.id,
                objectSummary: nil,
                jobDescription: visit.jobDescription,
                jobTypes: visit.jobTypes,
                buildingType: nil,
                constructionYear: nil,
                eraLabel: nil,
                collectedNotes: [],
                priorRiskHints: [],
                pinnedPhotos: [],
                isFirstTechnicalVisit: true
            )
        }
    }

    private func loadOrFetchChecklist() async {
        isLoadingChecklist = true
        errorMessage = nil
        defer { isLoadingChecklist = false }

        if let persisted = await checklistService.loadPersistedChecklist(visitId: visit.id) {
            checklist = persisted
            return
        }

        do {
            let fetched = try await checklistService.fetchAndLockChecklist(for: visit)
            try await checklistService.saveChecklist(fetched)
            checklist = fetched
        } catch {
            checklist = nil
            errorMessage = error.localizedDescription
        }
    }
}
