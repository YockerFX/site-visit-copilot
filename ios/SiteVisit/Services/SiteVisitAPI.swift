// HTTP client for the `/api/checklists` contract used by the voice copilot tab
// (templates, checklist visits, voice autofill, TTS). The audit/capture flow talks to the
// `/api/visits` pipeline through `Services/API/APIClient.swift` instead.

import Foundation

enum APIError: LocalizedError, Sendable {
    case invalidConfiguration(String)
    case httpError(statusCode: Int, detail: String)
    case decodingError(String)

    var errorDescription: String? {
        switch self {
        case .invalidConfiguration(let msg):
            return msg
        case .httpError(let statusCode, let detail):
            if statusCode == 401 {
                return "Auth failed (401): check your API token in Settings -> Test Panel."
            }
            return "Server error (\(statusCode)): \(detail)"
        case .decodingError(let msg):
            return "Could not decode response: \(msg)"
        }
    }
}

private struct ErrorEnvelope: Decodable {
    let detail: String?
}

struct SiteVisitAPI: Sendable {
    let baseURL: URL
    let apiToken: String
    let session: URLSession

    init(baseURL: URL, apiToken: String, session: URLSession = .shared) {
        self.baseURL = baseURL
        self.apiToken = apiToken
        self.session = session
    }

    private func makeRequest(path: String, method: String = "GET", authenticated: Bool = true) -> URLRequest {
        let cleanPath = path.hasPrefix("/") ? String(path.dropFirst()) : path
        let url = baseURL.appendingPathComponent(cleanPath)
        var req = URLRequest(url: url)
        req.httpMethod = method
        req.timeoutInterval = 45
        if authenticated && !apiToken.isEmpty {
            req.setValue("Bearer \(apiToken)", forHTTPHeaderField: "Authorization")
        }
        return req
    }

    private func performJSON<T: Decodable>(_ request: URLRequest, as type: T.Type) async throws -> T {
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIError.invalidConfiguration("Invalid HTTP response from server.")
        }
        guard (200..<300).contains(http.statusCode) else {
            let detail = (try? JSONDecoder().decode(ErrorEnvelope.self, from: data).detail)
                ?? String(data: data, encoding: .utf8)
                ?? HTTPURLResponse.localizedString(forStatusCode: http.statusCode)
            throw APIError.httpError(statusCode: http.statusCode, detail: detail)
        }
        do {
            return try JSONDecoder().decode(T.self, from: data)
        } catch {
            throw APIError.decodingError(error.localizedDescription)
        }
    }

    func checkHealth() async throws -> HealthResponse {
        let req = makeRequest(path: "/health", method: "GET", authenticated: false)
        return try await performJSON(req, as: HealthResponse.self)
    }

    func listTemplates() async throws -> [TemplateSummary] {
        let req = makeRequest(path: "/api/checklists/templates")
        return try await performJSON(req, as: [TemplateSummary].self)
    }

    func listVisits() async throws -> [VisitListEntry] {
        let req = makeRequest(path: "/api/checklists/visits")
        return try await performJSON(req, as: [VisitListEntry].self)
    }

    func createVisit(
        visitId: String?,
        templateId: String = "default",
        blocks: [String]? = nil
    ) async throws -> ChecklistVisit {
        struct Body: Encodable {
            let visit_id: String?
            let template_id: String
            let blocks: [String]?
        }
        var req = makeRequest(path: "/api/checklists/visits", method: "POST")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONEncoder().encode(
            Body(visit_id: visitId, template_id: templateId, blocks: blocks)
        )
        return try await performJSON(req, as: ChecklistVisit.self)
    }

    func getVisit(visitId: String) async throws -> ChecklistVisit {
        let req = makeRequest(path: "/api/checklists/visits/\(visitId)")
        return try await performJSON(req, as: ChecklistVisit.self)
    }

    func autofillTranscript(
        visitId: String,
        text: String,
        speaker: String = "consultant"
    ) async throws -> AutofillResponse {
        struct Body: Encodable {
            let transcript_text: String
            let speaker: String
        }
        var req = makeRequest(path: "/api/checklists/visits/\(visitId)/autofill-transcript", method: "POST")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONEncoder().encode(Body(transcript_text: text, speaker: speaker))
        return try await performJSON(req, as: AutofillResponse.self)
    }

    func uploadVoiceNote(
        visitId: String,
        wavData: Data,
        language: String = "de",
        speaker: String = "consultant",
        sampleRate: Int = 24_000
    ) async throws -> VoiceNoteAutofillResponse {
        let multipart = Self.buildAudioMultipartBody(
            wavData: wavData,
            filename: "voice_note.wav",
            fields: [
                ("language", language),
                ("speaker", speaker),
                ("sample_rate", String(sampleRate)),
            ]
        )
        var req = makeRequest(path: "/api/checklists/visits/\(visitId)/voice-note", method: "POST")
        req.setValue(multipart.contentType, forHTTPHeaderField: "Content-Type")
        req.httpBody = multipart.body
        req.timeoutInterval = 65
        return try await performJSON(req, as: VoiceNoteAutofillResponse.self)
    }

    func patchItem(
        visitId: String,
        itemId: String,
        selectedPartId: String? = nil,
        selectedPartIds: [String]? = nil,
        textValue: String? = nil,
        status: String? = nil,
        actor: String = "consultant",
        unlock: Bool = false
    ) async throws -> ChecklistVisit {
        struct Body: Encodable {
            let selected_part_id: String?
            let selected_part_ids: [String]?
            let text_value: String?
            let status: String?
            let actor: String
            let unlock: Bool
        }
        var req = makeRequest(path: "/api/checklists/visits/\(visitId)/items/\(itemId)", method: "PATCH")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONEncoder().encode(
            Body(
                selected_part_id: selectedPartId,
                selected_part_ids: selectedPartIds,
                text_value: textValue,
                status: status,
                actor: actor,
                unlock: unlock
            )
        )
        return try await performJSON(req, as: ChecklistVisit.self)
    }

    func speak(text: String, language: String = "de") async throws -> Data {
        struct Body: Encodable {
            let text: String
            let language: String
        }
        var req = makeRequest(path: "/api/voice/speak", method: "POST")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONEncoder().encode(Body(text: text, language: language))
        let (data, response) = try await session.data(for: req)
        guard let http = response as? HTTPURLResponse else {
            throw APIError.invalidConfiguration("Invalid text-to-speech response.")
        }
        guard (200..<300).contains(http.statusCode) else {
            let detail = (try? JSONDecoder().decode(ErrorEnvelope.self, from: data).detail)
                ?? HTTPURLResponse.localizedString(forStatusCode: http.statusCode)
            throw APIError.httpError(statusCode: http.statusCode, detail: detail)
        }
        return data
    }

    static func buildAudioMultipartBody(
        wavData: Data,
        filename: String,
        fields: [(String, String)],
        boundary: String = "SiteVisitBoundary-\(UUID().uuidString)"
    ) -> (contentType: String, body: Data) {
        var body = Data()
        for (name, value) in fields {
            body.append(Data("--\(boundary)\r\n".utf8))
            body.append(Data("Content-Disposition: form-data; name=\"\(name)\"\r\n\r\n".utf8))
            body.append(Data("\(value)\r\n".utf8))
        }
        body.append(Data("--\(boundary)\r\n".utf8))
        body.append(
            Data("Content-Disposition: form-data; name=\"audio\"; filename=\"\(filename)\"\r\n".utf8)
        )
        body.append(Data("Content-Type: audio/wav\r\n\r\n".utf8))
        body.append(wavData)
        body.append(Data("\r\n--\(boundary)--\r\n".utf8))
        return ("multipart/form-data; boundary=\(boundary)", body)
    }
}
