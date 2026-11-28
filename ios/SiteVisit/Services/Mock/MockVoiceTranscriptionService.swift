import Foundation

final class MockVoiceTranscriptionService: VoiceTranscriptionService, @unchecked Sendable {
    var simulatedError: Error?
    var customResult: VoiceTranscriptResult?

    init(simulatedError: Error? = nil, customResult: VoiceTranscriptResult? = nil) {
        self.simulatedError = simulatedError
        self.customResult = customResult
    }

    func checkHealth() async throws -> VoiceHealthStatus {
        if let simulatedError {
            throw simulatedError
        }
        return VoiceHealthStatus(isHealthy: true, engine: "mock-gradium-stt")
    }

    func transcribe(
        wavURL: URL,
        language: String,
        speaker: String
    ) async throws -> VoiceTranscriptResult {
        if let simulatedError {
            throw simulatedError
        }
        if let customResult {
            return customResult
        }

        let normalizedLang = language.lowercased()
        let isEnglish = normalizedLang == "en"
        let segment0Text = isEnglish
            ? "Customer wants a heat pump. Meter cabinet has older screw fuses."
            : "Kunde möchte eine Wärmepumpe. Zählerschrank hat alte Schraubsicherungen."
        let segment1Text = isEnglish
            ? "Heating basement has enough space for buffer storage."
            : "Heizungskeller bietet ausreichend Platz für den Pufferspeicher."

        return VoiceTranscriptResult(
            text: "\(segment0Text) \(segment1Text)",
            segments: [
                VoiceTranscriptSegment(
                    segment: 0,
                    speaker: speaker,
                    startSeconds: 0.0,
                    stopSeconds: 2.4,
                    text: segment0Text
                ),
                VoiceTranscriptSegment(
                    segment: 1,
                    speaker: speaker,
                    startSeconds: 2.4,
                    stopSeconds: 4.8,
                    text: segment1Text
                ),
            ],
            language: normalizedLang,
            durationMs: 4_800,
            processMs: 1.2,
            frameCount: 60,
            trimmedFrames: 2,
            residency: "offline-mock",
            engine: "mock-gradium-stt"
        )
    }
}
