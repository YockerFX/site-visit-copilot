import AVFoundation
import Foundation

@MainActor
protocol SpeechSynthesizing: AnyObject {
    var isSpeaking: Bool { get }
    func speak(_ text: String, language: String)
    func stopSpeaking()
}

@MainActor
final class AVSpeechSynthesizerAdapter: SpeechSynthesizing {
    private let synthesizer = AVSpeechSynthesizer()

    var isSpeaking: Bool {
        synthesizer.isSpeaking
    }

    func speak(_ text: String, language: String = "en-US") {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        if synthesizer.isSpeaking {
            synthesizer.stopSpeaking(at: .immediate)
        }
        let utterance = AVSpeechUtterance(string: trimmed)
        utterance.voice = AVSpeechSynthesisVoice(language: language)
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate
        synthesizer.speak(utterance)
    }

    func stopSpeaking() {
        if synthesizer.isSpeaking {
            synthesizer.stopSpeaking(at: .immediate)
        }
    }
}

enum FollowUpSpeechSelector {
    static func topSpokenPrompt(for result: VerificationResult) -> String? {
        guard result.outcome != .backendUnavailable else { return nil }
        guard let top = result.retakeIssues.first
            ?? result.missingIssues.first
            ?? result.riskAndConflictIssues.first
            ?? result.unresolvedIssues.first else {
            return nil
        }

        let prompt = top.instruction.trimmingCharacters(in: .whitespacesAndNewlines)
        if !prompt.isEmpty {
            return prompt
        }
        let title = top.title.trimmingCharacters(in: .whitespacesAndNewlines)
        return title.isEmpty ? nil : title
    }

    static func gateSpokenSummary(for result: VerificationResult) -> String? {
        guard result.outcome != .backendUnavailable else { return nil }
        guard !result.unresolvedIssues.isEmpty else { return nil }
        return LeaveSiteGateBuilder.gateSummaryText(from: result.unresolvedIssues)
    }
}
