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
