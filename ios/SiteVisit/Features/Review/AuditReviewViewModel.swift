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
            // Non-blocking hints stay listed but must not hide the standard submit.
            phase = verification.hasBlockingIssues ? .actionRequired : .passed
        } catch {
            DebugLog.log("Submit", "ERROR: \(error)")
            errorMessage = Self.plainMessage(for: error)
            result = VerificationResult(
                visitId: visitId,
                checkedAt: Date(),
                outcome: .backendUnavailable,
                summaryMessage: Self.plainMessage(for: error),
                issues: []
            )
            phase = .backendUnavailable
        }
    }

    func resolveIssueLocally(issueId: String) {
        guard var current = result else { return }
        if let index = current.issues.firstIndex(where: { $0.id == issueId }) {
            let issue = current.issues[index]
            current.issues[index].isResolved = true
            result = current
            if !current.hasBlockingIssues {
                phase = .passed
            }
            // Persist flag confirmation to backend when applicable.
            if issue.id.hasPrefix("flag:") || issue.id.hasPrefix("flag-") {
                Task { [syncService, visitId] in
                    do {
                        try await syncService.resolveFlag(
                            visitId: visitId,
                            flagId: issue.id,
                            status: "confirmed",
                            note: "Confirmed on site by consultant"
                        )
                    } catch {
                        await MainActor.run { [weak self] in
                            self?.errorMessage = "Confirmed locally (sync error: \(error.localizedDescription))"
                        }
                    }
                }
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
            DebugLog.log("Submit", "ERROR: \(error)")
            errorMessage = Self.plainMessage(for: error)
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
            // Surface sync notice visibly rather than silently swallowing errors.
            errorMessage = "Completed locally; exception will sync when online (\(error.localizedDescription))."
        }
        await visitRepository.updateVisitStatus(visitId: visitId, status: .forcePassed)
        isShowingForcePassSheet = false
        phase = .submitted(wasForcePassed: true)
        return true
    }

    /// Uwe should read a sentence, not "NSURLErrorDomain error -1009".
    static func plainMessage(for error: Error) -> String {
        guard let urlError = error as? URLError else { return error.localizedDescription }
        switch urlError.code {
        case .notConnectedToInternet, .networkConnectionLost, .dataNotAllowed:
            return "No internet connection. Everything is saved on this iPhone and syncs later."
        case .timedOut, .cannotConnectToHost, .cannotFindHost:
            return "The office server is not reachable right now. Everything is saved on this iPhone."
        default:
            return urlError.localizedDescription
        }
    }
}
