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
}
