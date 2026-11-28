import Foundation

protocol TokenStoring: Sendable {
    func readToken() -> String?
    func saveToken(_ token: String) throws
    func deleteToken() throws
}

protocol VoiceTranscriptionService: Sendable {
    func checkHealth() async throws -> VoiceHealthStatus
    func transcribe(
        wavURL: URL,
        language: String,
        speaker: String
    ) async throws -> VoiceTranscriptResult
}
