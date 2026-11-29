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

    var canStartAudit: Bool { checklist != nil && !isLoadingChecklist }

    var hasExistingProgress: Bool {
        guard let checklist else { return false }
        return checklist.allSlots.contains { $0.status != .pending }
    }

    var primaryButtonTitle: String {
        hasExistingProgress ? "Continue Walkthrough" : "Start Walkthrough"
    }

    private let repository: VisitRepository
    private let checklistService: ChecklistService
    private let syncService: AuditSyncService?

    init(
        visit: VisitSummary,
        repository: VisitRepository,
        checklistService: ChecklistService,
        syncService: AuditSyncService? = nil
    ) {
        self.visit = visit
        self.repository = repository
        self.checklistService = checklistService
        self.syncService = syncService
    }

    func load() async {
        async let briefTask: Void = loadBrief()
        async let checklistTask: Void = loadOrFetchChecklist()
        _ = await (briefTask, checklistTask)
    }

    func refresh() async {
        async let briefTask: Void = loadBrief()
        async let checklistTask: Void = forceFetchChecklist()
        _ = await (briefTask, checklistTask)
    }

    func retryChecklistLoad() async {
        await forceFetchChecklist()
    }

    func resolveFlag(_ flag: VisitFlagItem, status: String = "confirmed", note: String? = nil) async {
        guard let syncService else { return }
        do {
            try await syncService.resolveFlag(
                visitId: visit.id,
                flagId: flag.id,
                status: status,
                note: note
            )
            await loadBrief()
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func loadBrief() async {
        isLoadingBrief = true
        defer { isLoadingBrief = false }

        do {
            brief = try await repository.fetchObjectBrief(visitId: visit.id)
        } catch {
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
                openFlags: [],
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

    private func forceFetchChecklist() async {
        isLoadingChecklist = true
        errorMessage = nil
        defer { isLoadingChecklist = false }

        do {
            let fetched = try await checklistService.fetchAndLockChecklist(for: visit)
            try await checklistService.saveChecklist(fetched)
            checklist = fetched
        } catch {
            errorMessage = error.localizedDescription
        }
    }
}
