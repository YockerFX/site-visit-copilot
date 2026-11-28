import Foundation

struct VisitSummaryDTO: Codable, Sendable {
    let visit_id: String
    let checklist_id: String?
    let title: String?
    let street_address: String?
    let postal_code: String?
    let city: String?
    let homeowner_name: String?
    let scheduled_window: String?
    let is_current_visit: Bool?
    let era_bucket: String?
    let project_scope: [String]?
    let job_description: String?
    let building_type: String?
    let vnb_name: String?
    let open_flags_count: Int?
    let post_visit_action: String?
    let sync_state: String?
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
    let notes: [String]?
    let is_first_technical_visit: Bool?
}

struct ChecklistYBlockDTO: Codable, Sendable {
    let block_id: String
    let title: String
    let order: Int?
    let segments: [ChecklistYSegmentDTO]?
}

struct ChecklistYSegmentDTO: Codable, Sendable {
    let segment_id: String
    let title: String?
    let items: [ChecklistYItemDTO]?
}

struct ChecklistYItemDTO: Codable, Sendable {
    let item_id: String
    let slot_id: String?
    let title: String
    let prompt: String?
    let hint: String?
    let kind: String?
    let required: Bool?
    let choices: [String]?
    let unit: String?
    let status: String?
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
    let status: String?
}

struct ChecklistYSummaryDTO: Codable, Sendable {
    let template_name: String?
    let completed_items: Int?
    let total_items: Int?
}

struct ItemPatchDTO: Codable, Sendable {
    let expected_item_revision: Int?
    let actor: String
    let action: String
    let part_id: String?
    let text_value: String?
    let selected_part_id: String?
    let checked: Bool?
    let attachment_ids: [String]?
    let note: String?
}

struct FlagPatchDTO: Codable, Sendable {
    let status: String
    let actor: String
    let resolution_note: String
}

struct SubmitVisitRequestDTO: Codable, Sendable {
    let submission_completeness: String
    let exception_reason: String?
    let exception_note: String?
    let overridden_issue_ids: [String]
}
