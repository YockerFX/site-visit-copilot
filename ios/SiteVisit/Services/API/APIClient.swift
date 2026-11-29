import Foundation

enum APIClientError: Error, LocalizedError, Equatable {
    case invalidResponse
    case httpStatus(Int, String)
    case payloadTooLarge(maxBytes: Int)

    var errorDescription: String? {
        switch self {
        case .invalidResponse:
            return "Invalid response from backend server."
        case .httpStatus(401, _):
            return AuthMessages.sessionEnded
        case .httpStatus(403, _):
            return "Your account is not allowed to do this."
        case .httpStatus(let code, let body):
            let trimmed = body.trimmingCharacters(in: .whitespacesAndNewlines)
            return trimmed.isEmpty ? "Server returned HTTP \(code)." : "Server returned HTTP \(code): \(trimmed)"
        case .payloadTooLarge(let maxBytes):
            let maxMB = maxBytes / (1024 * 1024)
            return "Photo exceeds \(maxMB) MB upload limit."
        }
    }
}

final class APIClient: Sendable {
    static let maxPhotoUploadBytes = 15 * 1024 * 1024

    private let session: URLSession
    private let baseURLProvider: @Sendable () async -> URL
    private let tokenProvider: @Sendable () async -> String?
    /// Called with the bearer token that was rejected (nil if none was sent) after any 401.
    private let unauthorizedHandler: (@Sendable (String?) async -> Void)?

    init(
        session: URLSession = .shared,
        baseURLProvider: @escaping @Sendable () async -> URL,
        tokenProvider: @escaping @Sendable () async -> String? = { nil },
        unauthorizedHandler: (@Sendable (String?) async -> Void)? = nil
    ) {
        self.session = session
        self.baseURLProvider = baseURLProvider
        self.tokenProvider = tokenProvider
        self.unauthorizedHandler = unauthorizedHandler
    }

    /// POST /api/auth/login. Sends no bearer token and never triggers the 401 handler,
    /// because a wrong password is an input error, not an ended session.
    func login(username: String, password: String) async throws -> LoginResponseDTO {
        struct Body: Encodable {
            let username: String
            let password: String
        }
        var request = URLRequest(url: APIEndpoints.login(baseURL: await baseURL()))
        request.httpMethod = "POST"
        request.timeoutInterval = 20
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("ios", forHTTPHeaderField: "X-Client-Surface")
        request.setValue(UUID().uuidString, forHTTPHeaderField: "X-Request-Id")
        request.httpBody = try JSONEncoder().encode(Body(username: username, password: password))
        let (data, _) = try await perform(request, notifyOnUnauthorized: false)
        return try JSONDecoder().decode(LoginResponseDTO.self, from: data)
    }

    /// POST /api/auth/logout (204). A 401 here only means the session was already gone.
    func logout() async throws {
        var request = URLRequest(url: APIEndpoints.logout(baseURL: await baseURL()))
        request.httpMethod = "POST"
        request.timeoutInterval = 10
        await applyCommonHeaders(&request, idempotencyKey: nil)
        _ = try await perform(request, notifyOnUnauthorized: false)
    }

    func baseURL() async -> URL {
        await baseURLProvider()
    }

    func get<T: Decodable>(_ url: URL, as type: T.Type) async throws -> T {
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        await applyCommonHeaders(&request, idempotencyKey: nil)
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
        await applyCommonHeaders(&request, idempotencyKey: idempotencyKey)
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
        await applyCommonHeaders(&request, idempotencyKey: idempotencyKey)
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
        await applyCommonHeaders(&request, idempotencyKey: idempotencyKey)
        request.httpBody = try JSONEncoder().encode(body)
        _ = try await perform(request)
    }

    @discardableResult
    func uploadPhotoMultipart(
        visitId: String,
        jpegData: Data,
        filename: String,
        hintPartId: String?,
        idempotencyKey: String
    ) async throws -> Int {
        guard jpegData.count <= Self.maxPhotoUploadBytes else {
            throw APIClientError.payloadTooLarge(maxBytes: Self.maxPhotoUploadBytes)
        }

        let url = APIEndpoints.uploadPhoto(baseURL: await baseURL(), visitId: visitId)
        let boundary = "Boundary-\(UUID().uuidString)"
        let body = Self.buildPhotoMultipartBody(
            jpegData: jpegData,
            filename: filename,
            hintPartId: hintPartId,
            boundary: boundary
        )

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.timeoutInterval = 60
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        await applyCommonHeaders(&request, idempotencyKey: idempotencyKey)
        request.httpBody = body

        let (_, statusCode) = try await perform(request)
        return statusCode
    }

    static func buildPhotoMultipartBody(
        jpegData: Data,
        filename: String,
        hintPartId: String?,
        boundary: String
    ) -> Data {
        var body = Data()
        let lineBreak = "\r\n"

        if let hintPartId = hintPartId?.trimmingCharacters(in: .whitespacesAndNewlines), !hintPartId.isEmpty {
            body.append("--\(boundary)\(lineBreak)".data(using: .utf8)!)
            body.append("Content-Disposition: form-data; name=\"hint_part_id\"\(lineBreak)\(lineBreak)".data(using: .utf8)!)
            body.append("\(hintPartId)\(lineBreak)".data(using: .utf8)!)
        }

        let safeFilename = filename.replacingOccurrences(of: "\"", with: "_")
        body.append("--\(boundary)\(lineBreak)".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(safeFilename)\"\(lineBreak)".data(using: .utf8)!)
        body.append("Content-Type: image/jpeg\(lineBreak)\(lineBreak)".data(using: .utf8)!)
        body.append(jpegData)
        body.append(lineBreak.data(using: .utf8)!)
        body.append("--\(boundary)--\(lineBreak)".data(using: .utf8)!)
        return body
    }

    private func applyCommonHeaders(_ request: inout URLRequest, idempotencyKey: String?) async {
        request.setValue("ios", forHTTPHeaderField: "X-Client-Surface")
        request.setValue(UUID().uuidString, forHTTPHeaderField: "X-Request-Id")
        if let idempotencyKey {
            request.setValue(idempotencyKey, forHTTPHeaderField: "Idempotency-Key")
        }
        if let token = await tokenProvider()?.trimmingCharacters(in: .whitespacesAndNewlines), !token.isEmpty {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
    }

    private func perform(_ request: URLRequest, notifyOnUnauthorized: Bool = true) async throws -> (Data, Int) {
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIClientError.invalidResponse
        }
        guard (200...299).contains(http.statusCode) else {
            if http.statusCode == 401, notifyOnUnauthorized, let unauthorizedHandler {
                await unauthorizedHandler(Self.bearerToken(in: request))
            }
            let body = String(data: data, encoding: .utf8) ?? ""
            throw APIClientError.httpStatus(http.statusCode, body)
        }
        return (data, http.statusCode)
    }

    static func bearerToken(in request: URLRequest) -> String? {
        guard let header = request.value(forHTTPHeaderField: "Authorization"),
              header.hasPrefix("Bearer ") else {
            return nil
        }
        return String(header.dropFirst("Bearer ".count))
    }
}

/// Lets the container install its 401 handler after `init`, because the API client
/// has to exist before the container it reports to.
final class UnauthorizedNotifier: @unchecked Sendable {
    private let lock = NSLock()
    private var storedHandler: (@Sendable (String?) async -> Void)?

    func setHandler(_ handler: (@Sendable (String?) async -> Void)?) {
        lock.lock()
        defer { lock.unlock() }
        storedHandler = handler
    }

    func notify(sentToken: String?) async {
        lock.lock()
        let handler = storedHandler
        lock.unlock()
        await handler?(sentToken)
    }
}
