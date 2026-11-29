// Generic HTTP transport (JSON GET/POST/PATCH, JPEG upload, idempotency and auth headers)
// for the `/api/visits` pipeline contract used by the audit/capture flow. Endpoints live in
// `APIEndpoints.swift`; callers are in `LiveBackendServices.swift`. The voice copilot tab uses
// `Services/SiteVisitAPI.swift` for the separate `/api/checklists` contract.

import Foundation

enum APIClientError: Error, LocalizedError {
    case invalidResponse
    case httpStatus(Int, String)

    var errorDescription: String? {
        switch self {
        case .invalidResponse:
            return "Invalid response from backend server."
        case .httpStatus(401, _):
            return "Backend rejected the API token (401). Set API_TOKEN in Settings."
        case .httpStatus(404, _):
            return "Backend does not know this visit (404)."
        case .httpStatus(let code, let body):
            return "Server returned HTTP \(code): \(body)"
        }
    }
}

final class APIClient: Sendable {
    struct ConnectionSnapshot: Sendable {
        let baseURL: URL
        let apiToken: String?
    }

    private let session: URLSession
    private let connectionProvider: @Sendable () async -> ConnectionSnapshot

    init(
        session: URLSession = .shared,
        connectionProvider: @escaping @Sendable () async -> ConnectionSnapshot
    ) {
        self.session = session
        self.connectionProvider = connectionProvider
    }

    convenience init(
        session: URLSession = .shared,
        baseURLProvider: @escaping @Sendable () -> URL
    ) {
        self.init(session: session) {
            ConnectionSnapshot(baseURL: baseURLProvider(), apiToken: nil)
        }
    }

    func currentBaseURL() async -> URL {
        await connectionProvider().baseURL
    }

    func get<T: Decodable>(_ url: URL, as type: T.Type) async throws -> T {
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        let snapshot = await connectionProvider()
        applyCommonHeaders(&request, idempotencyKey: nil, apiToken: snapshot.apiToken)
        let (data, _) = try await perform(request)
        return try JSONDecoder().decode(T.self, from: data)
    }

    @discardableResult
    func post<Body: Encodable, Response: Decodable>(
        _ url: URL,
        body: Body,
        idempotencyKey: String,
        as responseType: Response.Type
    ) async throws -> Response {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let snapshot = await connectionProvider()
        applyCommonHeaders(&request, idempotencyKey: idempotencyKey, apiToken: snapshot.apiToken)
        request.httpBody = try JSONEncoder().encode(body)
        let (data, _) = try await perform(request)
        return try JSONDecoder().decode(Response.self, from: data)
    }

    func postEmptyResponse<Body: Encodable>(
        _ url: URL,
        body: Body,
        idempotencyKey: String
    ) async throws -> Int {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let snapshot = await connectionProvider()
        applyCommonHeaders(&request, idempotencyKey: idempotencyKey, apiToken: snapshot.apiToken)
        request.httpBody = try JSONEncoder().encode(body)
        let (_, statusCode) = try await perform(request)
        return statusCode
    }

    func patchEmptyResponse<Body: Encodable>(
        _ url: URL,
        body: Body,
        idempotencyKey: String
    ) async throws {
        var request = URLRequest(url: url)
        request.httpMethod = "PATCH"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let snapshot = await connectionProvider()
        applyCommonHeaders(&request, idempotencyKey: idempotencyKey, apiToken: snapshot.apiToken)
        request.httpBody = try JSONEncoder().encode(body)
        _ = try await perform(request)
    }

    /// Multipart upload of one already-sanitized JPEG to POST /api/visits/{id}/photos.
    @discardableResult
    func uploadJPEG(
        _ url: URL,
        jpegData: Data,
        filename: String,
        hintPartId: String?,
        idempotencyKey: String
    ) async throws -> String? {
        let boundary = "svc-\(UUID().uuidString)"
        var body = Data()
        func append(_ string: String) { body.append(Data(string.utf8)) }
        if let hintPartId, !hintPartId.isEmpty {
            append("--\(boundary)\r\nContent-Disposition: form-data; name=\"hint_part_id\"\r\n\r\n\(hintPartId)\r\n")
        }
        append("--\(boundary)\r\nContent-Disposition: form-data; name=\"file\"; filename=\"\(filename)\"\r\n")
        append("Content-Type: image/jpeg\r\n\r\n")
        body.append(jpegData)
        append("\r\n--\(boundary)--\r\n")

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        let snapshot = await connectionProvider()
        applyCommonHeaders(&request, idempotencyKey: idempotencyKey, apiToken: snapshot.apiToken)
        request.httpBody = body
        let (data, _) = try await perform(request)
        // The server id is what /sync accepts as evidence reference (#46); the local id is not.
        return (try? JSONDecoder().decode(UploadedPhotoDTO.self, from: data))?.photo_id
    }

    private struct UploadedPhotoDTO: Decodable {
        let photo_id: String
    }

    private func applyCommonHeaders(_ request: inout URLRequest, idempotencyKey: String?, apiToken: String?) {
        request.setValue("ios", forHTTPHeaderField: "X-Client-Surface")
        request.setValue(UUID().uuidString, forHTTPHeaderField: "X-Request-Id")
        if let idempotencyKey {
            request.setValue(idempotencyKey, forHTTPHeaderField: "Idempotency-Key")
        }
        if let token = apiToken?.trimmingCharacters(in: .whitespacesAndNewlines), !token.isEmpty {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
    }

    private func perform(_ request: URLRequest) async throws -> (Data, Int) {
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIClientError.invalidResponse
        }
        guard (200...299).contains(http.statusCode) else {
            let body = String(data: data, encoding: .utf8) ?? ""
            throw APIClientError.httpStatus(http.statusCode, body)
        }
        return (data, http.statusCode)
    }
}
