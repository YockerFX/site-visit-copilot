import Foundation

enum APIClientError: Error, LocalizedError {
    case invalidResponse
    case httpStatus(Int, String)

    var errorDescription: String? {
        switch self {
        case .invalidResponse:
            return "Invalid response from backend server."
        case .httpStatus(let code, let body):
            return "Server returned HTTP \(code): \(body)"
        }
    }
}

final class APIClient: Sendable {
    private let session: URLSession
    private let baseURLProvider: @Sendable () -> URL

    init(
        session: URLSession = .shared,
        baseURLProvider: @escaping @Sendable () -> URL
    ) {
        self.session = session
        self.baseURLProvider = baseURLProvider
    }

    var baseURL: URL { baseURLProvider() }

    func get<T: Decodable>(_ url: URL, as type: T.Type) async throws -> T {
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        applyCommonHeaders(&request, idempotencyKey: nil)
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
        applyCommonHeaders(&request, idempotencyKey: idempotencyKey)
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
        applyCommonHeaders(&request, idempotencyKey: idempotencyKey)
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
        applyCommonHeaders(&request, idempotencyKey: idempotencyKey)
        request.httpBody = try JSONEncoder().encode(body)
        _ = try await perform(request)
    }

    private func applyCommonHeaders(_ request: inout URLRequest, idempotencyKey: String?) {
        request.setValue("ios", forHTTPHeaderField: "X-Client-Surface")
        request.setValue(UUID().uuidString, forHTTPHeaderField: "X-Request-Id")
        if let idempotencyKey {
            request.setValue(idempotencyKey, forHTTPHeaderField: "Idempotency-Key")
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
