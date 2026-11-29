import Foundation

struct VisitSummaryDTO: Codable, Sendable {
    let visit_id: String
    let checklist_id: String?
    let title: String?
    let street_address: String?
    let postal_code: String?
    let city: String?
    let homeowner_name: String?
    let scheduled_date: String?
    let scheduled_window: String?
    let is_current_visit: Bool?
    let era_bucket: String?
    let project_scope: [String]?
    let job_description: String?
    let building_type: String?
    let vnb_name: String?
    let total_items: Int?
    let filled_items: Int?
    let needs_human_items: Int?
    let missing_required_items: Int?
    let open_flags_count: Int?
    let photo_count: Int?
    let audio_count: Int?
    let submission_status: String?
    let post_visit_action: String?
    let sync_state: String?

    init(
        visit_id: String,
        checklist_id: String? = nil,
        title: String? = nil,
        street_address: String? = nil,
        postal_code: String? = nil,
        city: String? = nil,
        homeowner_name: String? = nil,
        scheduled_date: String? = nil,
        scheduled_window: String? = nil,
        is_current_visit: Bool? = nil,
        era_bucket: String? = nil,
        project_scope: [String]? = nil,
        job_description: String? = nil,
        building_type: String? = nil,
        vnb_name: String? = nil,
        total_items: Int? = nil,
        filled_items: Int? = nil,
        needs_human_items: Int? = nil,
        missing_required_items: Int? = nil,
        open_flags_count: Int? = nil,
        photo_count: Int? = nil,
        audio_count: Int? = nil,
        submission_status: String? = nil,
        post_visit_action: String? = nil,
        sync_state: String? = nil
    ) {
        self.visit_id = visit_id
        self.checklist_id = checklist_id
        self.title = title
        self.street_address = street_address
        self.postal_code = postal_code
        self.city = city
        self.homeowner_name = homeowner_name
        self.scheduled_date = scheduled_date
        self.scheduled_window = scheduled_window
        self.is_current_visit = is_current_visit
        self.era_bucket = era_bucket
        self.project_scope = project_scope
        self.job_description = job_description
        self.building_type = building_type
        self.vnb_name = vnb_name
        self.total_items = total_items
        self.filled_items = filled_items
        self.needs_human_items = needs_human_items
        self.missing_required_items = missing_required_items
        self.open_flags_count = open_flags_count
        self.photo_count = photo_count
        self.audio_count = audio_count
        self.submission_status = submission_status
        self.post_visit_action = post_visit_action
        self.sync_state = sync_state
    }
}

struct ProvenanceBadgeDTO: Codable, Sendable {
    let source_type: String
    let source_id: String
    let label: String
    let quote: String?
    let time_seconds: Double?
    let speaker: String?
    let photo_id: String?
    let bbox: [Int]?
    let confidence: Double?
}

struct ChecklistYDTO: Codable, Sendable {
    let contract_version: String?
    let visit_id: String
    let checklist_id: String?
    let visit_revision: Int?
    let intake: IntakeDTO?
    let blocks: [ChecklistYBlockDTO]?
    let flags: [FlagDTO]?
    let d3_insights: [D3InsightDTO]?
    let summary: ChecklistYSummaryDTO?
}

struct IntakeDTO: Codable, Sendable {
    let object_summary: String?
    let job_description: String?
    let project_scope: [String]?
    let building_type: String?
    let construction_year: Int?
    let era_bucket: String?
    let postal_code: String?
    let street_address: String?
    let city: String?
    let homeowner_name: String?
    let scheduled_date: String?
    let scheduled_window: String?
    let visit_label: String?
    let notes: [String]?
    let is_first_technical_visit: Bool?

    init(
        object_summary: String? = nil,
        job_description: String? = nil,
        project_scope: [String]? = nil,
        building_type: String? = nil,
        construction_year: Int? = nil,
        era_bucket: String? = nil,
        postal_code: String? = nil,
        street_address: String? = nil,
        city: String? = nil,
        homeowner_name: String? = nil,
        scheduled_date: String? = nil,
        scheduled_window: String? = nil,
        visit_label: String? = nil,
        notes: [String]? = nil,
        is_first_technical_visit: Bool? = nil
    ) {
        self.object_summary = object_summary
        self.job_description = job_description
        self.project_scope = project_scope
        self.building_type = building_type
        self.construction_year = construction_year
        self.era_bucket = era_bucket
        self.postal_code = postal_code
        self.street_address = street_address
        self.city = city
        self.homeowner_name = homeowner_name
        self.scheduled_date = scheduled_date
        self.scheduled_window = scheduled_window
        self.visit_label = visit_label
        self.notes = notes
        self.is_first_technical_visit = is_first_technical_visit
    }
}

struct ChecklistYBlockDTO: Codable, Sendable {
    let block_id: String
    let title: String
    let order: Int?
    let visible: Bool?
    let segments: [ChecklistYSegmentDTO]?

    enum CodingKeys: String, CodingKey {
        case block_id, block_index, title, name, order, visible, segments
    }

    init(
        block_id: String,
        title: String,
        order: Int? = nil,
        visible: Bool? = true,
        segments: [ChecklistYSegmentDTO]? = nil
    ) {
        self.block_id = block_id
        self.title = title
        self.order = order
        self.visible = visible
        self.segments = segments
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let idx = try c.decodeIfPresent(Int.self, forKey: .block_index)
        self.block_id = try c.decodeIfPresent(String.self, forKey: .block_id)
            ?? (idx.map { "block-\($0)" } ?? UUID().uuidString)
        self.title = try c.decodeIfPresent(String.self, forKey: .name)
            ?? (try c.decodeIfPresent(String.self, forKey: .title))
            ?? "Section"
        self.order = try c.decodeIfPresent(Int.self, forKey: .order) ?? idx
        self.visible = try c.decodeIfPresent(Bool.self, forKey: .visible)
        self.segments = try c.decodeIfPresent([ChecklistYSegmentDTO].self, forKey: .segments)
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(block_id, forKey: .block_id)
        try c.encode(title, forKey: .title)
        try c.encodeIfPresent(order, forKey: .order)
        try c.encodeIfPresent(visible, forKey: .visible)
        try c.encodeIfPresent(segments, forKey: .segments)
    }
}

struct ChecklistYSegmentDTO: Codable, Sendable {
    let segment_id: String
    let title: String?
    let visible: Bool?
    let items: [ChecklistYItemDTO]?

    enum CodingKeys: String, CodingKey {
        case segment_id, segment_index, title, name, visible, items
    }

    init(
        segment_id: String,
        title: String? = nil,
        visible: Bool? = true,
        items: [ChecklistYItemDTO]? = nil
    ) {
        self.segment_id = segment_id
        self.title = title
        self.visible = visible
        self.items = items
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let idx = try c.decodeIfPresent(Int.self, forKey: .segment_index)
        self.segment_id = try c.decodeIfPresent(String.self, forKey: .segment_id)
            ?? (idx.map { "seg-\($0)" } ?? UUID().uuidString)
        self.title = try c.decodeIfPresent(String.self, forKey: .name)
            ?? (try c.decodeIfPresent(String.self, forKey: .title))
        self.visible = try c.decodeIfPresent(Bool.self, forKey: .visible)
        self.items = try c.decodeIfPresent([ChecklistYItemDTO].self, forKey: .items)
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(segment_id, forKey: .segment_id)
        try c.encodeIfPresent(title, forKey: .title)
        try c.encodeIfPresent(visible, forKey: .visible)
        try c.encodeIfPresent(items, forKey: .items)
    }
}

struct PartStateDTO: Codable, Sendable {
    let part_id: String
    let label: String
    let required: Bool?
    let status: String?
    let checked: Bool?
    let attachment_ids: [String]?
    let max_attachments: Int?
    let fact_id: String?
    let confidence: Double?
    let provenance: [ProvenanceBadgeDTO]?
    let review_reasons: [String]?
}

struct ChecklistYItemDTO: Codable, Sendable {
    let item_id: String
    let slot_id: String?
    let item_type: String?
    let title: String
    let description: String?
    let prompt: String?
    let hint: String?
    let kind: String?
    let canonical_key: String?
    let required: Bool?
    let visible: Bool?
    let choices: [String]?
    let unit: String?
    let status: String?
    let item_revision: Int?
    let locked_by_user: Bool?
    let selected_part_id: String?
    let text_value: String?
    let parts: [PartStateDTO]?
    let confidence: Double?
    let review_reasons: [String]?
    let provenance: [ProvenanceBadgeDTO]?

    init(
        item_id: String,
        slot_id: String? = nil,
        item_type: String? = nil,
        title: String,
        description: String? = nil,
        prompt: String? = nil,
        hint: String? = nil,
        kind: String? = nil,
        canonical_key: String? = nil,
        required: Bool? = nil,
        visible: Bool? = true,
        choices: [String]? = nil,
        unit: String? = nil,
        status: String? = nil,
        item_revision: Int? = 1,
        locked_by_user: Bool? = false,
        selected_part_id: String? = nil,
        text_value: String? = nil,
        parts: [PartStateDTO]? = nil,
        confidence: Double? = nil,
        review_reasons: [String]? = nil,
        provenance: [ProvenanceBadgeDTO]? = nil
    ) {
        self.item_id = item_id
        self.slot_id = slot_id
        self.item_type = item_type
        self.title = title
        self.description = description
        self.prompt = prompt
        self.hint = hint
        self.kind = kind
        self.canonical_key = canonical_key
        self.required = required
        self.visible = visible
        self.choices = choices
        self.unit = unit
        self.status = status
        self.item_revision = item_revision
        self.locked_by_user = locked_by_user
        self.selected_part_id = selected_part_id
        self.text_value = text_value
        self.parts = parts
        self.confidence = confidence
        self.review_reasons = review_reasons
        self.provenance = provenance
    }
}

struct D3InsightDTO: Codable, Sendable {
    let d3_fact_id: String
    let tier: String?
    let title: String
    let posterior: Double?
    let ci_lower_95: Double?
    let cost_delta_eur_min: Int?
    let cost_delta_eur_max: Int?
    let norm_ref: String?
    let action_prompt: String?
    let status: String?
}

struct FlagDTO: Codable, Sendable {
    let flag_id: String
    let reason: String?
    let severity: String?
    let title: String
    let detail: String?
    let item_id: String?
    let part_id: String?
    let rule_code: String?
    let status: String?
    let provenance: [ProvenanceBadgeDTO]?

    init(
        flag_id: String,
        reason: String? = nil,
        severity: String? = nil,
        title: String,
        detail: String? = nil,
        item_id: String? = nil,
        part_id: String? = nil,
        rule_code: String? = nil,
        status: String? = nil,
        provenance: [ProvenanceBadgeDTO]? = nil
    ) {
        self.flag_id = flag_id
        self.reason = reason
        self.severity = severity
        self.title = title
        self.detail = detail
        self.item_id = item_id
        self.part_id = part_id
        self.rule_code = rule_code
        self.status = status
        self.provenance = provenance
    }
}

struct ChecklistYSummaryDTO: Codable, Sendable {
    let template_name: String?
    let checklist_id: String?
    let title: String?
    let completed_items: Int?
    let filled_items: Int?
    let total_items: Int?
    let missing_required_items: Int?
    let open_flags_count: Int?
    let submission_status: String?

    init(
        template_name: String? = nil,
        checklist_id: String? = nil,
        title: String? = nil,
        completed_items: Int? = nil,
        filled_items: Int? = nil,
        total_items: Int? = nil,
        missing_required_items: Int? = nil,
        open_flags_count: Int? = nil,
        submission_status: String? = nil
    ) {
        self.template_name = template_name
        self.checklist_id = checklist_id
        self.title = title
        self.completed_items = completed_items
        self.filled_items = filled_items
        self.total_items = total_items
        self.missing_required_items = missing_required_items
        self.open_flags_count = open_flags_count
        self.submission_status = submission_status
    }
}

struct ReadinessIssueDTO: Codable, Sendable {
    let issue_id: String
    let severity: String
    let category: String
    let title: String
    let detail: String
    let item_id: String?
    let part_id: String?
    let flag_id: String?
    let blocking: Bool
}

struct ReadinessReportDTO: Codable, Sendable {
    let visit_id: String
    let visit_revision: Int
    let is_ready_to_leave: Bool
    let recommended_action: String
    let summary_message: String
    let completion_pct: Double
    let total_items: Int
    let filled_items: Int
    let missing_required_items: Int
    let missing_required_photos: Int
    let open_conflicts: Int
    let open_critical_flags: Int
    let pending_photo_analysis: Int?
    let blocking_issues: [ReadinessIssueDTO]
    let warnings: [ReadinessIssueDTO]
    let submission_status: String
}

struct ProcessVisitResponseDTO: Codable, Sendable {
    let visit_id: String
    let visit_revision: Int
    let processed_photo_ids: [String]
    let failed_photo_ids: [String]
    let checklist_y: ChecklistYDTO
    let readiness: ReadinessReportDTO
}

struct PhotoCaptureResponseDTO: Codable, Sendable {
    let photo_id: String
    let filename: String?
    let mime_type: String?
    let byte_size: Int?
    let hint_part_id: String?
}

struct VisitVoiceNoteResponseDTO: Codable, Sendable {
    let visit_id: String
    let audio_id: String?
    let transcript_text: String?
    let voice_engine: String?
    let visit_revision: Int?
    let copilot_reply: String?
}

struct ItemPatchDTO: Codable, Sendable {
    let expected_item_revision: Int
    let actor: String
    let action: String
    let part_id: String?
    let text_value: String?
    let selected_part_id: String?
    let checked: Bool?
    let attachment_ids: [String]?
    let signer_name: String?
    let note: String?
}

struct FlagPatchDTO: Codable, Sendable {
    let status: String
    let actor: String
    let resolution_note: String?
}

struct SubmitVisitRequestDTO: Codable, Sendable {
    let submission_completeness: String
    let exception_reason: String?
    let exception_note: String?
    let overridden_issue_ids: [String]
}
