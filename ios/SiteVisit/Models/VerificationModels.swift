import Foundation

enum FlagSeverity: String, Codable, Hashable, Sendable {
    case info
    case warning
    case critical

    var label: String {
        switch self {
        case .info: return "Info"
        case .warning: return "Warning"
        case .critical: return "Critical"
        }
    }

    var systemImage: String {
        switch self {
        case .info: return "info.circle.fill"
        case .warning: return "exclamationmark.triangle.fill"
        case .critical: return "exclamationmark.octagon.fill"
        }
    }
}

enum VerificationIssueKind: String, Codable, Hashable, Sendable {
    case retakePhoto = "retake_photo"
    case missingItem = "missing_item"
    case riskFlag = "risk_flag"
    case conflict
}

struct VerificationIssue: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let kind: VerificationIssueKind
    let severity: FlagSeverity
    let title: String
    let instruction: String
    let reasonDetail: String?
    let slotId: String?
    let zoneId: String?
    let itemId: String?
    let photoId: String?
    let blocking: Bool
    var isResolved: Bool
    let priority: Int
    let choices: [String]
    let isPlannerRequest: Bool

    init(
        id: String,
        kind: VerificationIssueKind,
        severity: FlagSeverity,
        title: String,
        instruction: String,
        reasonDetail: String?,
        slotId: String?,
        zoneId: String?,
        itemId: String?,
        photoId: String?,
        blocking: Bool,
        isResolved: Bool,
        priority: Int = 2,
        choices: [String] = [],
        isPlannerRequest: Bool = false
    ) {
        self.id = id
        self.kind = kind
        self.severity = severity
        self.title = title
        self.instruction = instruction
        self.reasonDetail = reasonDetail
        self.slotId = slotId
        self.zoneId = zoneId
        self.itemId = itemId
        self.photoId = photoId
        self.blocking = blocking
        self.isResolved = isResolved
        self.priority = priority
        self.choices = choices
        self.isPlannerRequest = isPlannerRequest || id.hasPrefix("request-") || id.hasPrefix("followup-request-")
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(String.self, forKey: .id)
        kind = try container.decode(VerificationIssueKind.self, forKey: .kind)
        severity = try container.decode(FlagSeverity.self, forKey: .severity)
        title = try container.decode(String.self, forKey: .title)
        instruction = try container.decode(String.self, forKey: .instruction)
        reasonDetail = try container.decodeIfPresent(String.self, forKey: .reasonDetail)
        slotId = try container.decodeIfPresent(String.self, forKey: .slotId)
        zoneId = try container.decodeIfPresent(String.self, forKey: .zoneId)
        itemId = try container.decodeIfPresent(String.self, forKey: .itemId)
        photoId = try container.decodeIfPresent(String.self, forKey: .photoId)
        blocking = try container.decode(Bool.self, forKey: .blocking)
        isResolved = try container.decode(Bool.self, forKey: .isResolved)
        priority = try container.decodeIfPresent(Int.self, forKey: .priority) ?? 2
        choices = try container.decodeIfPresent([String].self, forKey: .choices) ?? []
        let decodedFlag = try container.decodeIfPresent(Bool.self, forKey: .isPlannerRequest) ?? false
        isPlannerRequest = decodedFlag || id.hasPrefix("request-") || id.hasPrefix("followup-request-")
    }
}

enum VerificationOutcome: String, Codable, Hashable, Sendable {
    case passed
    case actionRequired = "action_required"
    case backendUnavailable = "backend_unavailable"
}

struct VerificationResult: Hashable, Codable, Sendable {
    let visitId: String
    let checkedAt: Date
    let outcome: VerificationOutcome
    let summaryMessage: String
    var issues: [VerificationIssue]

    var retakeIssues: [VerificationIssue] {
        issues.filter { !$0.isResolved && $0.kind == .retakePhoto }
    }

    var missingIssues: [VerificationIssue] {
        issues.filter { !$0.isResolved && $0.kind == .missingItem }
    }

    var riskAndConflictIssues: [VerificationIssue] {
        issues.filter { !$0.isResolved && ($0.kind == .riskFlag || $0.kind == .conflict) }
    }

    var unresolvedIssues: [VerificationIssue] {
        issues.filter { !$0.isResolved }
    }

    var hasBlockingIssues: Bool {
        issues.contains { !$0.isResolved && $0.blocking }
    }
}

enum ForcePassReason: String, Codable, CaseIterable, Identifiable, Hashable, Sendable {
    case aiFalsePositive = "ai_false_positive"
    case areaInaccessible = "area_inaccessible"
    case homeownerFollowUp = "homeowner_followup"
    case consultantVerified = "consultant_verified"
    case other

    var id: String { rawValue }

    /// Reasons offered in the UI. `consultantVerified` stays decodable for records saved by older builds
    /// but is not selectable: "all evidence complete" contradicts leaving with open items.
    static var selectableReasons: [ForcePassReason] {
        allCases.filter { $0 != .consultantVerified }
    }

    var label: String {
        switch self {
        case .aiFalsePositive: return "AI check incorrect — verified on site"
        case .areaInaccessible: return "Area locked or inaccessible"
        case .homeownerFollowUp: return "Homeowner will send photo later"
        case .consultantVerified: return "All required evidence is complete"
        case .other: return "Other field exception"
        }
    }
}

struct ForcePassRecord: Hashable, Codable, Sendable {
    let visitId: String
    let reason: ForcePassReason
    let note: String
    let overriddenIssueIds: [String]
    let confirmedByConsultant: Bool
    let createdAt: Date
}
