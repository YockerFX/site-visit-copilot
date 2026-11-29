import Foundation
import Observation

enum ReviewPhase: Equatable, Sendable {
    case idle
    case submitting(stepIndex: Int)
    case passed
    case actionRequired
    case backendUnavailable
    case completing
    case submitted(wasForcePassed: Bool)
}

@MainActor
@Observable
final class AuditReviewViewModel {
    let visitId: String
    private(set) var phase: ReviewPhase = .idle
    private(set) var result: VerificationResult?
    private(set) var errorMessage: String?
    var isShowingForcePassSheet = false
    var selectedForcePassReason: ForcePassReason = .consultantVerified
    var forcePassNote: String = ""
    var forcePassConfirmed = false

    var canConfirmForcePass: Bool {
        forcePassConfirmed
            && (selectedForcePassReason != .other
                || !forcePassNote.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
    }

    private let syncService: AuditSyncService
    private let visitRepository: VisitRepository

    init(
        visitId: String,
        syncService: AuditSyncService,
        visitRepository: VisitRepository
    ) {
        self.visitId = visitId
        self.syncService = syncService
        self.visitRepository = visitRepository
    }

    func runSubmission(
        checklist: AuditChecklist,
        photos: [CapturedPhoto],
        audioNotes: [AudioNote],
        draftFacts: [OnDeviceDraftFact]
    ) async {
        phase = .submitting(stepIndex: 0)
        errorMessage = nil

        do {
            phase = .submitting(stepIndex: 1)
            let verification = try await syncService.submitAudit(
                visitId: visitId,
                checklist: checklist,
                photos: photos,
                audioNotes: audioNotes,
                draftFacts: draftFacts
            )
            phase = .submitting(stepIndex: 2)
            result = verification
            if verification.outcome == .passed || !verification.hasBlockingIssues {
                phase = verification.unresolvedIssues.isEmpty ? .passed : .actionRequired
            } else {
                phase = .actionRequired
            }
        } catch {
            errorMessage = error.localizedDescription
            result = VerificationResult(
                visitId: visitId,
                checkedAt: Date(),
                outcome: .backendUnavailable,
                summaryMessage: "Offline or server unreachable. All photos and notes are safely saved on this iPhone.",
                issues: []
            )
            phase = .backendUnavailable
        }
    }

    func resolveIssueLocally(issueId: String) {
        guard var current = result else { return }
        if let index = current.issues.firstIndex(where: { $0.id == issueId }) {
            current.issues[index].isResolved = true
            result = current
            if current.unresolvedIssues.isEmpty {
                phase = .passed
            }
        }
    }

    func confirmStandardFinish() async -> Bool {
        phase = .completing
        errorMessage = nil
        do {
            try await syncService.completeVisit(visitId: visitId, forcePass: nil)
            await visitRepository.updateVisitStatus(visitId: visitId, status: .submitted)
            phase = .submitted(wasForcePassed: false)
            return true
        } catch {
            errorMessage = error.localizedDescription
            phase = .backendUnavailable
            return false
        }
    }

    func confirmForcePass() async -> Bool {
        guard canConfirmForcePass else { return false }
        phase = .completing
        errorMessage = nil

        let record = ForcePassRecord(
            visitId: visitId,
            reason: selectedForcePassReason,
            note: forcePassNote.trimmingCharacters(in: .whitespacesAndNewlines),
            overriddenIssueIds: result?.unresolvedIssues.map(\.id) ?? [],
            confirmedByConsultant: true,
            createdAt: Date()
        )

        do {
            try await syncService.completeVisit(visitId: visitId, forcePass: record)
        } catch {
            // Even when offline, Force Pass queues locally and completes the field visit.
        }
        await visitRepository.updateVisitStatus(visitId: visitId, status: .forcePassed)
        isShowingForcePassSheet = false
        phase = .submitted(wasForcePassed: true)
        return true
    }
}
