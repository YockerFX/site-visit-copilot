import Foundation

struct VisitPacketDTO: Codable, Sendable {
    let visit_id: String
    let checklist_id: String?
    let template_name: String?
    let job_types: [String]?
    let form: PacketFormDTO
}

struct PacketFormDTO: Codable, Sendable {
    let zones: [PacketZoneDTO]
}

struct PacketZoneDTO: Codable, Sendable {
    let id: String
    let title: String
    let order: Int?
    let slots: [PacketSlotDTO]
}

struct PacketSlotDTO: Codable, Sendable {
    let id: String
    let title: String
    let prompt: String?
    let hint: String?
    let kind: String?
    let required: Bool?
    let target_category: String?
    let fact_keys: [String]?
    let choices: [String]?
    let unit: String?
}

enum TypedJSONValue: Codable, Equatable, Sendable {
    case string(String)
    case number(Double)
    case bool(Bool)

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if let boolValue = try? container.decode(Bool.self) {
            self = .bool(boolValue)
        } else if let doubleValue = try? container.decode(Double.self) {
            self = .number(doubleValue)
        } else {
            self = .string(try container.decode(String.self))
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .string(let value): try container.encode(value)
        case .number(let value): try container.encode(value)
        case .bool(let value): try container.encode(value)
        }
    }
}

struct SyncAnswerDTO: Codable, Equatable, Sendable {
    let client_id: String
    let slot_id: String
    let value: TypedJSONValue
    let captured_at: String
}

struct SyncPhotoDTO: Codable, Equatable, Sendable {
    let client_id: String
    let slot_id: String?
    let filename: String
    let captured_at: String
    let sharpness: Double?
    let quality_issues: [String]
    let description: String?

    init(
        client_id: String,
        slot_id: String?,
        filename: String,
        captured_at: String,
        sharpness: Double?,
        quality_issues: [String],
        description: String? = nil
    ) {
        self.client_id = client_id
        self.slot_id = slot_id
        self.filename = filename
        self.captured_at = captured_at
        self.sharpness = sharpness
        self.quality_issues = quality_issues
        self.description = description
    }
}

struct SyncAudioDTO: Codable, Equatable, Sendable {
    let client_id: String
    let zone_id: String?
    let filename: String
    let duration_s: Double
    let captured_at: String
    let transcript: String?

    init(
        client_id: String,
        zone_id: String?,
        filename: String,
        duration_s: Double,
        captured_at: String,
        transcript: String? = nil
    ) {
        self.client_id = client_id
        self.zone_id = zone_id
        self.filename = filename
        self.duration_s = duration_s
        self.captured_at = captured_at
        self.transcript = transcript
    }
}

struct SyncDraftFactDTO: Codable, Equatable, Sendable {
    let key: String
    let value: String
    let confidence: Double
    let source: String
    let validated: Bool
    let source_photo_id: String?
}

struct SyncBatchDTO: Codable, Equatable, Sendable {
    let client_batch_id: String
    let answers: [SyncAnswerDTO]
    let photos: [SyncPhotoDTO]
    let audio: [SyncAudioDTO]
    let draft_facts: [SyncDraftFactDTO]
}

struct FollowUpDTO: Codable, Equatable, Sendable {
    let id: String
    let item_id: String?
    let slot_id: String?
    let zone_id: String?
    let kind: String?
    let prompt_de: String?
    let prompt: String?
    let reason: String?
    let why_de: String?
    let priority: Int?
    let answer_type: String?
    let choices: [String]?
}

struct SyncResponseDTO: Codable, Equatable, Sendable {
    let accepted: Bool?
    let followups: [FollowUpDTO]?
}
