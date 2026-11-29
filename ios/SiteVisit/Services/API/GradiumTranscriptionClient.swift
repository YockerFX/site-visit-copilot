import Foundation

final class GradiumTranscriptionClient: VoiceTranscriptionService, @unchecked Sendable {
    private let session: URLSession
    private let connectionProvider: @Sendable () async -> VoiceConnectionSnapshot
    private let unauthorizedHandler: (@Sendable (String?) async -> Void)?

    init(
        session: URLSession = .shared,
        unauthorizedHandler: (@Sendable (String?) async -> Void)? = nil,
        connectionProvider: @escaping @Sendable () async -> VoiceConnectionSnapshot
    ) {
        self.session = session
        self.unauthorizedHandler = unauthorizedHandler
        self.connectionProvider = connectionProvider
    }

    func checkHealth() async throws -> VoiceHealthStatus {
        let snapshot = await connectionProvider()
        let url = try GradiumTranscriptionAdapter.endpointURL(
            baseURL: snapshot.baseURL,
            path: GradiumVoiceEndpoints.health
        )
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 10
        request.setValue("ios", forHTTPHeaderField: "X-Client-Surface")

        let (data, response) = try await performRequest(request)
        if let httpError = GradiumTranscriptionAdapter.mapHTTPStatus(response.statusCode, body: data) {
            throw httpError
        }

        do {
            let dto = try JSONDecoder().decode(VoiceHealthDTO.self, from: data)
            return GradiumTranscriptionAdapter.mapHealth(dto)
        } catch {
            throw VoiceServiceError.decodingFailure(error.localizedDescription)
        }
    }

    func transcribe(
        wavURL: URL,
        language: String,
        speaker: String
    ) async throws -> VoiceTranscriptResult {
        let snapshot = await connectionProvider()
        let token = try requireToken(from: snapshot)
        let url = try GradiumTranscriptionAdapter.endpointURL(
            baseURL: snapshot.baseURL,
            path: GradiumVoiceEndpoints.transcribe
        )

        let wavData: Data
        do {
            wavData = try Data(contentsOf: wavURL)
        } catch {
            throw VoiceServiceError.badRequest("Could not read local audio file: \(error.localizedDescription)")
        }

        let boundary = "Boundary-\(UUID().uuidString)"
        let body = GradiumTranscriptionAdapter.buildMultipartTranscribeBody(
            wavData: wavData,
            filename: wavURL.lastPathComponent,
            language: language,
            speaker: speaker,
            sampleRate: PCM16WavEncoder.gradiumSampleRate,
            channels: 1,
            trimSilence: true,
            boundary: boundary
        )

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.timeoutInterval = 65
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        request.setValue("ios", forHTTPHeaderField: "X-Client-Surface")
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        request.httpBody = body

        let (data, response) = try await performRequest(request)
        if response.statusCode == 401, let unauthorizedHandler {
            await unauthorizedHandler(token)
        }
        if let httpError = GradiumTranscriptionAdapter.mapHTTPStatus(response.statusCode, body: data) {
            throw httpError
        }

        do {
            let dto = try JSONDecoder().decode(TranscribeResponseDTO.self, from: data)
            return GradiumTranscriptionAdapter.mapTranscribe(dto)
        } catch {
            throw VoiceServiceError.decodingFailure(error.localizedDescription)
        }
    }

    private func requireToken(from snapshot: VoiceConnectionSnapshot) throws -> String {
        guard let token = snapshot.apiToken?.trimmingCharacters(in: .whitespacesAndNewlines), !token.isEmpty else {
            throw VoiceServiceError.missingAPIToken
        }
        return token
    }

    private func performRequest(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            throw VoiceServiceError.transportFailure(error.localizedDescription)
        }
        guard let http = response as? HTTPURLResponse else {
            throw VoiceServiceError.transportFailure("Non-HTTP response received.")
        }
        return (data, http)
    }
}
