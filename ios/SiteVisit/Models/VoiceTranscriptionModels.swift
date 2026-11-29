import Foundation

enum VoiceLanguage: String, Codable, CaseIterable, Identifiable, Sendable {
    case de
    case en
    case fr
    case es
    case pt
    case any

    var id: String { rawValue }

    var displayName: String {
        switch self {
        case .de: return "German (de)"
        case .en: return "English (en)"
        case .fr: return "French (fr)"
        case .es: return "Spanish (es)"
        case .pt: return "Portuguese (pt)"
        case .any: return "Auto-detect (any)"
        }
    }
}

struct VoiceHealthStatus: Equatable, Hashable, Sendable {
    let isHealthy: Bool
    let engine: String
}

struct VoiceTranscriptSegment: Identifiable, Equatable, Hashable, Codable, Sendable {
    let segment: Int
    let speaker: String
    let startSeconds: Double
    let stopSeconds: Double?
    let text: String

    var id: Int { segment }
}

struct VoiceTranscriptResult: Equatable, Hashable, Codable, Sendable {
    let text: String
    let segments: [VoiceTranscriptSegment]
    let language: String
    let durationMs: Int
    let processMs: Double
    let frameCount: Int
    let trimmedFrames: Int
    let residency: String
    let engine: String
}

struct VoiceConnectionSnapshot: Equatable, Sendable {
    let baseURL: String
    let apiToken: String?
}

enum VoiceServiceError: LocalizedError, Equatable, Sendable {
    case invalidBaseURL(String)
    case missingAPIToken
    case unauthorized
    case serverNotConfigured(String)
    case badRequest(String)
    case payloadTooLarge
    case upstreamFailure(String)
    case transportFailure(String)
    case decodingFailure(String)

    var errorDescription: String? {
        switch self {
        case let .invalidBaseURL(url):
            return "Voice service address is not valid. Check it in Settings, Advanced."
        case .missingAPIToken:
            return "Voice service sign-in is missing. Sign in again."
        case .unauthorized:
            return "Voice note not turned into text. Your sign-in ended. Sign in again."
        case let .serverNotConfigured(detail):
            return "Voice service is not set up. Ask the planner for help."
        case let .badRequest(detail):
            return "Voice note could not be sent. Record it again."
        case .payloadTooLarge:
            return "Voice note is too long to send. Record a shorter note."
        case let .upstreamFailure(detail):
            return "Voice note not turned into text. The voice service had a problem. Try again."
        case let .transportFailure(detail):
            return "Voice note not turned into text. Check your connection and try again."
        case let .decodingFailure(detail):
            return "Voice note not turned into text. The reply was unclear. Try again."
        }
    }
}
