import Foundation

/// User-facing copy shared by the sign-in screen, Settings and the offline queue.
enum AuthMessages {
    static let sessionEnded = "Your session has ended. Please sign in again."
    static let wrongCredentials = "Username or password is wrong."
    static let tooManyAttempts = "Too many attempts. Please wait a moment."
    static let unreachable = "Can't reach the office server. Check the server address in Settings."
    static let invalidResponse = "The office server sent an unexpected answer. Please try again."
    static let missingFields = "Enter your username and password."
    static let storageFailure = "Signed in, but this iPhone could not save the session. Please try again."
    static let waitingForSignIn = "Waiting for sign-in"
}

/// Account the server returned at login. Not a secret, so it lives in UserDefaults.
struct AuthUser: Codable, Equatable, Sendable {
    let username: String
    let displayName: String
    let role: String

    enum CodingKeys: String, CodingKey {
        case username
        case displayName = "display_name"
        case role
    }

    /// Never empty, so "Signed in as ..." always reads sensibly.
    var shownName: String {
        let trimmed = displayName.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? username : trimmed
    }
}

/// Non-secret half of a login. The token itself only ever goes into the Keychain.
struct AuthSession: Codable, Equatable, Sendable {
    let user: AuthUser
    let expiresAt: Date

    /// A small leeway so a request is not sent with a token that expires mid-flight.
    func isExpired(now: Date = Date(), leeway: TimeInterval = 30) -> Bool {
        now.addingTimeInterval(leeway) >= expiresAt
    }
}

/// POST /api/auth/login 200 body.
struct LoginResponseDTO: Decodable, Equatable, Sendable {
    let token: String
    let expiresAt: String
    let user: AuthUser

    enum CodingKeys: String, CodingKey {
        case token
        case expiresAt = "expires_at"
        case user
    }
}

/// Parses the server's ISO8601 UTC timestamps, including Python's microsecond
/// precision and values without a zone designator (treated as UTC).
enum AuthDateParser {
    static func parse(_ raw: String) -> Date? {
        let normalized = normalize(raw)
        let withFraction = ISO8601DateFormatter()
        withFraction.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = withFraction.date(from: normalized) {
            return date
        }
        let plain = ISO8601DateFormatter()
        plain.formatOptions = [.withInternetDateTime]
        return plain.date(from: normalized)
    }

    static func normalize(_ raw: String) -> String {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        let chars = Array(trimmed.replacingOccurrences(of: " ", with: "T"))
        guard let tIndex = chars.firstIndex(of: "T") else { return trimmed }

        let datePart = String(chars[...tIndex])
        let timePart = Array(chars[(tIndex + 1)...])
        let zoneIndex = timePart.firstIndex(where: { $0 == "Z" || $0 == "+" || $0 == "-" })
        let core = zoneIndex.map { String(timePart[..<$0]) } ?? String(timePart)
        let zone = zoneIndex.map { String(timePart[$0...]) } ?? "Z"

        var normalizedCore = core
        if let dot = core.firstIndex(of: ".") {
            let whole = String(core[..<dot])
            var fraction = String(core[core.index(after: dot)...].prefix(3))
            while fraction.count < 3 { fraction += "0" }
            normalizedCore = "\(whole).\(fraction)"
        }
        return datePart + normalizedCore + zone
    }
}

/// Everything that can go wrong on the sign-in screen, mapped to plain wording.
enum SignInError: Error, Equatable, LocalizedError {
    case missingFields
    case wrongCredentials
    case tooManyAttempts
    case unreachable
    case server(Int)
    case invalidResponse
    case storageFailure

    var errorDescription: String? { message }

    var message: String {
        switch self {
        case .missingFields:
            return AuthMessages.missingFields
        case .wrongCredentials:
            return AuthMessages.wrongCredentials
        case .tooManyAttempts:
            return AuthMessages.tooManyAttempts
        case .unreachable:
            return AuthMessages.unreachable
        case .server(let code):
            return "The office server had a problem (HTTP \(code)). Please try again."
        case .invalidResponse:
            return AuthMessages.invalidResponse
        case .storageFailure:
            return AuthMessages.storageFailure
        }
    }

    static func map(_ error: Error) -> SignInError {
        if let signIn = error as? SignInError {
            return signIn
        }
        if let api = error as? APIClientError {
            switch api {
            case .httpStatus(401, _):
                return .wrongCredentials
            case .httpStatus(429, _):
                return .tooManyAttempts
            case .httpStatus(let code, _):
                return .server(code)
            case .invalidResponse, .payloadTooLarge:
                return .invalidResponse
            }
        }
        if error is URLError {
            return .unreachable
        }
        if error is DecodingError {
            return .invalidResponse
        }
        // Anything else that stops a request before an answer arrives is a connectivity problem.
        return .unreachable
    }
}

/// Pure input rules for the sign-in form.
enum SignInForm {
    /// Server usernames are lowercase [a-z0-9._-]; phones love to capitalise the first letter.
    static func normalizedUsername(_ raw: String) -> String {
        raw.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    }

    static func canSubmit(username: String, password: String) -> Bool {
        !normalizedUsername(username).isEmpty && !password.isEmpty
    }
}

/// Counts what would be stranded by signing out.
enum PendingUploads {
    static func count(in snapshot: SyncQueueSnapshot) -> Int {
        snapshot.pendingCount + snapshot.syncingCount + snapshot.failedCount
    }

    static func signOutWarning(count: Int) -> String {
        let noun = count == 1 ? "photo or note is" : "photos and notes are"
        return "\(count) \(noun) not uploaded yet. They stay on this iPhone and upload after you sign in again."
    }
}
