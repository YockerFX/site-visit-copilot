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
            return "Invalid voice backend URL: \(url)"
        case .missingAPIToken:
            return "Missing API token. Enter the backend API_TOKEN in Settings -> Test Panel."
        case .unauthorized:
            return "Unauthorized (401). Check that API_TOKEN matches the backend server."
        case let .serverNotConfigured(detail):
            return "Backend server not configured: \(detail)"
        case let .badRequest(detail):
            return "Invalid voice request: \(detail)"
        case .payloadTooLarge:
            return "Audio upload exceeds the 15 MiB server limit."
        case let .upstreamFailure(detail):
            return "Gradium upstream error: \(detail)"
        case let .transportFailure(detail):
            return "Network error: \(detail)"
        case let .decodingFailure(detail):
            return "Failed to parse voice backend response: \(detail)"
        }
    }
}
