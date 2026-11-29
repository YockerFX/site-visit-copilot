import Foundation

struct VoiceHealthDTO: Decodable, Sendable {
    let ok: Bool
    let voiceEngine: String

    enum CodingKeys: String, CodingKey {
        case ok
        case voiceEngine = "voice_engine"
    }
}

struct TranscriptSegmentDTO: Decodable, Sendable {
    let segment: Int
    let speaker: String
    let startS: Double
    let stopS: Double?
    let text: String

    enum CodingKeys: String, CodingKey {
        case segment
        case speaker
        case startS = "start_s"
        case stopS = "stop_s"
        case text
    }
}

struct TranscribeResponseDTO: Decodable, Sendable {
    let text: String
    let segments: [TranscriptSegmentDTO]
    let language: String
    let durationMs: Int
    let processMs: Double
    let frameCount: Int
    let trimmedFrames: Int
    let residency: String
    let engine: String

    enum CodingKeys: String, CodingKey {
        case text
        case segments
        case language
        case durationMs = "duration_ms"
        case processMs = "process_ms"
        case frameCount = "frame_count"
        case trimmedFrames = "trimmed_frames"
        case residency
        case engine
    }
}

struct FastAPIErrorDTO: Decodable, Sendable {
    let detail: String?
}
