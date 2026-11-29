import Foundation
import Observation
import UIKit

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
    private(set) var isSpeechMuted: Bool
    var isShowingForcePassSheet = false
    /// Nothing is preselected: the consultant has to pick why they are leaving with open items.
    var selectedForcePassReason: ForcePassReason?
    var forcePassNote: String = ""

    var canConfirmForcePass: Bool {
        guard let reason = selectedForcePassReason else { return false }
        return reason != .other
            || !forcePassNote.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    var orderedIssues: [VerificationIssue] {
        LeaveSiteGateBuilder.orderedIssues(result?.issues ?? [])
    }

    var plannerRequestIssues: [VerificationIssue] {
        orderedIssues.filter { $0.isPlannerRequest }
    }

    var gateSummaryText: String {
        LeaveSiteGateBuilder.gateSummaryText(from: result?.issues ?? [])
    }

    private let syncService: AuditSyncService
    private let visitRepository: VisitRepository
    private let speechSynthesizer: SpeechSynthesizing
    private let setMutedHandler: (Bool) -> Void
    private let isRecordingProvider: () -> Bool
    private let hapticHandler: @MainActor (UINotificationFeedbackGenerator.FeedbackType) -> Void

    init(
        visitId: String,
        syncService: AuditSyncService,
        visitRepository: VisitRepository,
        speechSynthesizer: SpeechSynthesizing? = nil,
        isMutedProvider: () -> Bool = { false },
        setMutedHandler: @escaping (Bool) -> Void = { _ in },
        isRecordingProvider: @escaping () -> Bool = { false },
        hapticHandler: (@MainActor (UINotificationFeedbackGenerator.FeedbackType) -> Void)? = nil
    ) {
        self.visitId = visitId
        self.syncService = syncService
        self.visitRepository = visitRepository
        self.speechSynthesizer = speechSynthesizer ?? AVSpeechSynthesizerAdapter()
        self.isSpeechMuted = isMutedProvider()
        self.setMutedHandler = setMutedHandler
        self.isRecordingProvider = isRecordingProvider
        self.hapticHandler = hapticHandler ?? { type in
            UINotificationFeedbackGenerator().notificationOccurred(type)
        }
    }

    func toggleSpeechMute() {
        isSpeechMuted.toggle()
        setMutedHandler(isSpeechMuted)
        if isSpeechMuted {
            speechSynthesizer.stopSpeaking()
        }
    }

    func stopSpeaking() {
        speechSynthesizer.stopSpeaking()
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
            if verification.outcome == .passed || verification.unresolvedIssues.isEmpty {
                phase = .passed
                hapticHandler(.success)
            } else {
                phase = .actionRequired
                hapticHandler(.warning)
                speakTopFollowUpIfAllowed(for: verification)
            }
        } catch {
            let message = error.localizedDescription
            errorMessage = message
            let summary: String
            if case APIClientError.httpStatus(401, _) = error {
                summary = LiveUploadJobTransport.authFailureMessage
            } else if case APIClientError.httpStatus(403, _) = error {
                summary = LiveUploadJobTransport.authFailureMessage
            } else {
                summary = "Could not reach the office. Your photos and notes are saved on this iPhone. Try again when online."
            }
            result = VerificationResult(
                visitId: visitId,
                checkedAt: Date(),
                outcome: .backendUnavailable,
                summaryMessage: summary,
                issues: []
            )
            phase = .backendUnavailable
            hapticHandler(.warning)
        }
    }

    func resolveIssueLocally(issueId: String) {
        guard var current = result else { return }
        if let index = current.issues.firstIndex(where: { $0.id == issueId }) {
            current.issues[index].isResolved = true
            result = current
            if current.unresolvedIssues.isEmpty {
                phase = .passed
                speechSynthesizer.stopSpeaking()
                hapticHandler(.success)
            }
        }
    }

    func resolveConflictChoice(issueId: String, choice: String) {
        speechSynthesizer.stopSpeaking()
        resolveIssueLocally(issueId: issueId)
        hapticHandler(.success)
    }

    func speakGateSummary() {
        guard !isSpeechMuted, !isRecordingProvider(), let result else { return }
        guard let summary = FollowUpSpeechSelector.gateSpokenSummary(for: result) else { return }
        speechSynthesizer.speak(summary, language: "en-US")
    }

    func confirmStandardFinish() async -> Bool {
        speechSynthesizer.stopSpeaking()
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
        guard canConfirmForcePass, let reason = selectedForcePassReason else { return false }
        speechSynthesizer.stopSpeaking()
        phase = .completing
        errorMessage = nil

        let record = ForcePassRecord(
            visitId: visitId,
            reason: reason,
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

    private func speakTopFollowUpIfAllowed(for verification: VerificationResult) {
        guard !isSpeechMuted, !isRecordingProvider() else { return }
        guard let prompt = FollowUpSpeechSelector.topSpokenPrompt(for: verification) else { return }
        speechSynthesizer.speak(prompt, language: "en-US")
    }
}
