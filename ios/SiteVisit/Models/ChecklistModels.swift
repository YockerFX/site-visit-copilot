// Wire models for the backend's `/api/checklists` contract (templates, checklist visits,
// voice autofill, TTS). Used by the voice copilot tab via `SiteVisitAPI` and
// `VisitWorkspaceViewModel`. The audit/capture flow uses the separate `/api/visits`
// pipeline contract in `VisitModels.swift` / `AuditModels.swift`; the two sets are
// intentionally kept apart because the backend exposes two different shapes.

import Foundation

struct HealthResponse: Codable, Sendable {
    let ok: Bool
    let templatesLoaded: [String]?
    let voiceEngine: String?
    let aiLayer: Bool?

    enum CodingKeys: String, CodingKey {
        case ok
        case templatesLoaded = "templates_loaded"
        case voiceEngine = "voice_engine"
        case aiLayer = "ai_layer"
    }
}

struct TemplateSummary: Codable, Identifiable, Sendable {
    let id: String
    let name: String
    let type: String
    let version: String
    let source: String
    let blockCount: Int
    let segmentCount: Int
    let itemCount: Int
    let fillableItemCount: Int
    let photoSlotCount: Int
    let signatureCount: Int
    let blockNames: [String]

    enum CodingKeys: String, CodingKey {
        case id, name, type, version, source
        case blockCount = "block_count"
        case segmentCount = "segment_count"
        case itemCount = "item_count"
        case fillableItemCount = "fillable_item_count"
        case photoSlotCount = "photo_slot_count"
        case signatureCount = "signature_count"
        case blockNames = "block_names"
    }
}

struct PartDef: Codable, Identifiable, Sendable {
    let id: String
    let text: String?
    let title: String?
    let description: String?
    let required: Bool?

    var displayLabel: String {
        let candidate = (text ?? title ?? id).trimmingCharacters(in: .whitespacesAndNewlines)
        return candidate.isEmpty ? id : candidate
    }
}

struct ItemDef: Codable, Identifiable, Sendable {
    let id: String
    let type: String
    let title: String
    let description: String
    let required: Bool
    let parts: [PartDef]
    let sourceHint: String?
    let fillableByAI: Bool?

    enum CodingKeys: String, CodingKey {
        case id, type, title, description, required, parts
        case sourceHint = "source_hint"
        case fillableByAI = "fillable_by_ai"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(String.self, forKey: .id)
        type = try c.decode(String.self, forKey: .type)
        title = try c.decode(String.self, forKey: .title)
        description = try c.decodeIfPresent(String.self, forKey: .description) ?? ""
        required = try c.decodeIfPresent(Bool.self, forKey: .required) ?? false
        parts = try c.decodeIfPresent([PartDef].self, forKey: .parts) ?? []
        sourceHint = try c.decodeIfPresent(String.self, forKey: .sourceHint)
        fillableByAI = try c.decodeIfPresent(Bool.self, forKey: .fillableByAI)
    }
}

struct SegmentDef: Codable, Identifiable, Sendable {
    let name: String
    let textColor: String?
    let backgroundColor: String?
    let items: [ItemDef]

    var id: String { name }
}

struct BlockDef: Codable, Identifiable, Sendable {
    let name: String
    let textColor: String?
    let backgroundColor: String?
    let segments: [SegmentDef]

    var id: String { name }
}

struct ChecklistTemplate: Codable, Identifiable, Sendable {
    let id: String
    let name: String
    let type: String
    let version: String
    let source: String
    let blocks: [BlockDef]
}

enum ItemValue: Codable, Equatable, Sendable {
    case string(String)
    case strings([String])

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if let str = try? container.decode(String.self) {
            self = .string(str)
        } else if let arr = try? container.decode([String].self) {
            self = .strings(arr)
        } else {
            throw DecodingError.typeMismatch(
                ItemValue.self,
                DecodingError.Context(
                    codingPath: decoder.codingPath,
                    debugDescription: "Expected String or [String] for ItemState.value"
                )
            )
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .string(let s):
            try container.encode(s)
        case .strings(let arr):
            try container.encode(arr)
        }
    }

    var displayText: String {
        switch self {
        case .string(let s):
            return s
        case .strings(let arr):
            return arr.joined(separator: ", ")
        }
    }
}

struct EvidenceEntry: Codable, Identifiable, Sendable {
    let type: String
    let factId: String
    let segment: Int?
    let speaker: String?
    let startS: Double?
    let stopS: Double?
    let quote: String?
    let file: String?
    let text: String?

    var id: String { factId }

    enum CodingKeys: String, CodingKey {
        case type, segment, speaker, quote, file, text
        case factId = "fact_id"
        case startS = "start_s"
        case stopS = "stop_s"
    }
}

struct ItemState: Codable, Identifiable, Sendable {
    let itemId: String
    let itemType: String
    let blockName: String
    let segmentName: String
    let title: String
    let required: Bool
    let sourceHint: String
    let fillableByAI: Bool
    let status: String
    let value: ItemValue?
    let selectedPartId: String?
    let selectedPartIds: [String]
    let textValue: String?
    let attachmentIds: [String]
    let confidence: Double?
    let evidence: [EvidenceEntry]
    let note: String?
    let source: String
    let lockedByUser: Bool
    let updatedAt: String

    var id: String { itemId }

    enum CodingKeys: String, CodingKey {
        case title, required, status, value, confidence, evidence, note, source
        case itemId = "item_id"
        case itemType = "item_type"
        case blockName = "block_name"
        case segmentName = "segment_name"
        case sourceHint = "source_hint"
        case fillableByAI = "fillable_by_ai"
        case selectedPartId = "selected_part_id"
        case selectedPartIds = "selected_part_ids"
        case textValue = "text_value"
        case attachmentIds = "attachment_ids"
        case lockedByUser = "locked_by_user"
        case updatedAt = "updated_at"
    }
}

struct ChecklistFlag: Codable, Identifiable, Sendable {
    let id: String
    let level: String
    let kind: String
    let itemId: String?
    let text: String
    let evidence: [EvidenceEntry]

    enum CodingKeys: String, CodingKey {
        case id, level, kind, text, evidence
        case itemId = "item_id"
    }
}

struct TranscriptSegmentIn: Codable, Identifiable, Sendable {
    let segment: Int
    let speaker: String
    let startS: Double
    let stopS: Double?
    let text: String

    var id: Int { segment }

    enum CodingKeys: String, CodingKey {
        case segment, speaker, text
        case startS = "start_s"
        case stopS = "stop_s"
    }
}

struct VisitChecklistSummary: Codable, Sendable {
    let totalActiveItems: Int
    let filledItems: Int
    let missingItems: Int
    let conflictItems: Int
    let needsHumanItems: Int
    let requiredMissingItems: Int
    let completionPct: Double
    let openFlagsCount: Int

    enum CodingKeys: String, CodingKey {
        case totalActiveItems = "total_active_items"
        case filledItems = "filled_items"
        case missingItems = "missing_items"
        case conflictItems = "conflict_items"
        case needsHumanItems = "needs_human_items"
        case requiredMissingItems = "required_missing_items"
        case completionPct = "completion_pct"
        case openFlagsCount = "open_flags_count"
    }
}

struct ChecklistVisit: Codable, Identifiable, Sendable {
    let visitId: String
    let templateId: String
    let checklistType: String
    let revision: Int
    let createdAt: String
    let updatedAt: String
    let template: ChecklistTemplate
    let items: [String: ItemState]
    let flags: [ChecklistFlag]
    let transcriptSegments: [TranscriptSegmentIn]
    let summary: VisitChecklistSummary

    var id: String { visitId }

    enum CodingKeys: String, CodingKey {
        case revision, template, items, flags, summary
        case visitId = "visit_id"
        case templateId = "template_id"
        case checklistType = "checklist_type"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
        case transcriptSegments = "transcript_segments"
    }
}

struct VisitListEntry: Codable, Identifiable, Sendable {
    let visitId: String
    let templateId: String
    let checklistType: String
    let revision: Int
    let createdAt: String
    let updatedAt: String
    let summary: VisitChecklistSummary

    var id: String { visitId }

    enum CodingKeys: String, CodingKey {
        case revision, summary
        case visitId = "visit_id"
        case templateId = "template_id"
        case checklistType = "checklist_type"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
    }
}

struct AutofillResponse: Codable, Sendable {
    let visit: ChecklistVisit
    let updatedItemIds: [String]
    let conflictItemIds: [String]
    let skippedLockedItemIds: [String]
    let rejectedUngroundedCount: Int
    let engine: String
    let missingRequiredTitles: [String]

    enum CodingKeys: String, CodingKey {
        case visit, engine
        case updatedItemIds = "updated_item_ids"
        case conflictItemIds = "conflict_item_ids"
        case skippedLockedItemIds = "skipped_locked_item_ids"
        case rejectedUngroundedCount = "rejected_ungrounded_count"
        case missingRequiredTitles = "missing_required_titles"
    }
}

struct VoiceNoteAutofillResponse: Codable, Sendable {
    let transcriptText: String
    let segments: [TranscriptSegmentIn]
    let voiceEngine: String
    let residency: String
    let autofill: AutofillResponse
    let copilotReply: String

    enum CodingKeys: String, CodingKey {
        case segments, residency, autofill
        case transcriptText = "transcript_text"
        case voiceEngine = "voice_engine"
        case copilotReply = "copilot_reply"
    }
}

struct LiveChecklistUpdate: Codable, Sendable {
    let visitId: String
    let revision: Int
    let updatedItemIds: [String]
    let conflictItemIds: [String]
    let missingRequiredTitles: [String]
    let summary: VisitChecklistSummary
    let engine: String

    enum CodingKeys: String, CodingKey {
        case revision, summary, engine
        case visitId = "visit_id"
        case updatedItemIds = "updated_item_ids"
        case conflictItemIds = "conflict_item_ids"
        case missingRequiredTitles = "missing_required_titles"
    }
}

enum LiveVoiceEvent: Sendable {
    case ready(engine: String, residency: String, visitId: String?)
    case partial(text: String)
    case transcript(text: String)
    case checklistUpdate(LiveChecklistUpdate)
    case replyText(text: String)
    case replyAudio(wavData: Data)
    case ttsWarning(detail: String)
    case error(detail: String)
    case endOfStream
}
