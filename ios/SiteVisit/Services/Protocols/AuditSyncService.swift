import Foundation

protocol AuditSyncService: Sendable {
    func submitAudit(
        visitId: String,
        checklist: AuditChecklist,
        photos: [CapturedPhoto],
        audioNotes: [AudioNote],
        draftFacts: [OnDeviceDraftFact]
    ) async throws -> VerificationResult

    func fetchVerification(visitId: String) async throws -> VerificationResult

    func completeVisit(visitId: String, forcePass: ForcePassRecord?) async throws

    func patchChecklistItem(
        visitId: String,
        slot: ChecklistSlot,
        choice: String?,
        textValue: String?,
        markNotApplicable: Bool
    ) async throws

    func resolveFlag(
        visitId: String,
        flagId: String,
        status: String,
        note: String?
    ) async throws
}

extension AuditSyncService {
    func patchChecklistItem(
        visitId: String,
        slot: ChecklistSlot,
        choice: String?,
        textValue: String?,
        markNotApplicable: Bool
    ) async throws {}

    func resolveFlag(
        visitId: String,
        flagId: String,
        status: String,
        note: String?
    ) async throws {}
}
