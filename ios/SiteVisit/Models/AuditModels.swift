// Audit flow models for the backend's `/api/visits` pipeline contract: capture modes,
// checklist zones and slots, captured photos, audio notes and on-device draft facts.
// Used by the guided capture flow (`AuditSessionViewModel`). The voice copilot tab uses
// the separate `/api/checklists` contract in `ChecklistModels.swift`.

import Foundation

enum CaptureMode: String, Codable, CaseIterable, Identifiable, Hashable, Sendable {
    case auto
    case manual

    var id: String { rawValue }
    var title: String { self == .auto ? "Walkthrough" : "Checklist" }
}

enum SlotKind: String, Codable, Hashable, Sendable {
    case photo
    case choice
    case number
    case freetext
    case audio
}

enum SlotStatus: String, Codable, Hashable, Sendable {
    case pending
    case captured
    case skipped
    case retakeNeeded = "retake_needed"
    case verified

    var label: String {
        switch self {
        case .pending: return "Pending"
        case .captured: return "Captured"
        case .skipped: return "Skipped"
        case .retakeNeeded: return "Retake Needed"
        case .verified: return "Verified"
        }
    }

    var systemImage: String {
        switch self {
        case .pending: return "circle"
        case .captured: return "checkmark.circle.fill"
        case .skipped: return "minus.circle.fill"
        case .retakeNeeded: return "arrow.clockwise.circle.fill"
        case .verified: return "checkmark.seal.fill"
        }
    }
}

enum EquipmentCategory: String, Codable, CaseIterable, Hashable, Sendable {
    case meterCabinet = "meter_cabinet"
    case mainFuseLabel = "main_fuse_label"
    case houseConnectionBox = "house_connection_box"
    case heaterNameplate = "heater_nameplate"
    case heatingSystem = "heating_system"
    case heatPump = "heat_pump"
    case roofOverview = "roof"
    case roofCloseUp = "roof_closeup"
    case outdoorUnitLocation = "outdoor_unit"
    case other

    var shortLabel: String {
        switch self {
        case .meterCabinet: return "Meter"
        case .mainFuseLabel: return "Main Fuse"
        case .houseConnectionBox: return "HAK"
        case .heaterNameplate: return "Nameplate"
        case .heatingSystem: return "Heating"
        case .heatPump: return "Heat Pump"
        case .roofOverview: return "Roof"
        case .roofCloseUp: return "Roof Edge"
        case .outdoorUnitLocation: return "Outdoor"
        case .other: return "Extra"
        }
    }

    var displayName: String {
        switch self {
        case .meterCabinet: return "Meter Cabinet"
        case .mainFuseLabel: return "Main Fuse Label"
        case .houseConnectionBox: return "House Connection Box"
        case .heaterNameplate: return "Heater Nameplate"
        case .heatingSystem: return "Heating System"
        case .heatPump: return "Heat Pump"
        case .roofOverview: return "Roof Overview"
        case .roofCloseUp: return "Roof Close-Up"
        case .outdoorUnitLocation: return "Outdoor Unit Location"
        case .other: return "Site Photo"
        }
    }
}

struct ChecklistSlot: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let zoneId: String
    let title: String
    let prompt: String
    let hint: String?
    let kind: SlotKind
    let required: Bool
    let targetCategory: EquipmentCategory?
    let factKeys: [String]
    let choices: [String]
    let unit: String?
    var status: SlotStatus
    var capturedPhotoIds: [String]
    var textAnswer: String?
    var selectedChoice: String?
    var numericAnswer: Double?
    var skipReason: String?

    // Grounded backend Checklist Y metadata (optional so legacy fixtures decode seamlessly)
    var itemId: String?
    var partId: String?
    var choicePartIds: [String: String]
    var itemRevision: Int
    var evidenceSummary: String?
    var evidencePhotoId: String?
    var evidenceSourceType: String?
    var confidence: Double?
    var reviewReasons: [String]
    var lockedByUser: Bool
    var remoteAttachmentIds: [String]

    init(
        id: String,
        zoneId: String,
        title: String,
        prompt: String,
        hint: String?,
        kind: SlotKind,
        required: Bool,
        targetCategory: EquipmentCategory?,
        factKeys: [String],
        choices: [String],
        unit: String?,
        status: SlotStatus,
        capturedPhotoIds: [String],
        textAnswer: String? = nil,
        selectedChoice: String? = nil,
        numericAnswer: Double? = nil,
        skipReason: String? = nil,
        itemId: String? = nil,
        partId: String? = nil,
        choicePartIds: [String: String] = [:],
        itemRevision: Int = 1,
        evidenceSummary: String? = nil,
        evidencePhotoId: String? = nil,
        evidenceSourceType: String? = nil,
        confidence: Double? = nil,
        reviewReasons: [String] = [],
        lockedByUser: Bool = false,
        remoteAttachmentIds: [String] = []
    ) {
        self.id = id
        self.zoneId = zoneId
        self.title = title
        self.prompt = prompt
        self.hint = hint
        self.kind = kind
        self.required = required
        self.targetCategory = targetCategory
        self.factKeys = factKeys
        self.choices = choices
        self.unit = unit
        self.status = status
        self.capturedPhotoIds = capturedPhotoIds
        self.textAnswer = textAnswer
        self.selectedChoice = selectedChoice
        self.numericAnswer = numericAnswer
        self.skipReason = skipReason
        self.itemId = itemId
        self.partId = partId
        self.choicePartIds = choicePartIds
        self.itemRevision = itemRevision
        self.evidenceSummary = evidenceSummary
        self.evidencePhotoId = evidencePhotoId
        self.evidenceSourceType = evidenceSourceType
        self.confidence = confidence
        self.reviewReasons = reviewReasons
        self.lockedByUser = lockedByUser
        self.remoteAttachmentIds = remoteAttachmentIds
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(String.self, forKey: .id)
        zoneId = try c.decode(String.self, forKey: .zoneId)
        title = try c.decode(String.self, forKey: .title)
        prompt = try c.decode(String.self, forKey: .prompt)
        hint = try c.decodeIfPresent(String.self, forKey: .hint)
        kind = try c.decode(SlotKind.self, forKey: .kind)
        required = try c.decode(Bool.self, forKey: .required)
        targetCategory = try c.decodeIfPresent(EquipmentCategory.self, forKey: .targetCategory)
        factKeys = try c.decodeIfPresent([String].self, forKey: .factKeys) ?? []
        choices = try c.decodeIfPresent([String].self, forKey: .choices) ?? []
        unit = try c.decodeIfPresent(String.self, forKey: .unit)
        status = try c.decode(SlotStatus.self, forKey: .status)
        capturedPhotoIds = try c.decodeIfPresent([String].self, forKey: .capturedPhotoIds) ?? []
        textAnswer = try c.decodeIfPresent(String.self, forKey: .textAnswer)
        selectedChoice = try c.decodeIfPresent(String.self, forKey: .selectedChoice)
        numericAnswer = try c.decodeIfPresent(Double.self, forKey: .numericAnswer)
        skipReason = try c.decodeIfPresent(String.self, forKey: .skipReason)
        itemId = try c.decodeIfPresent(String.self, forKey: .itemId)
        partId = try c.decodeIfPresent(String.self, forKey: .partId)
        choicePartIds = try c.decodeIfPresent([String: String].self, forKey: .choicePartIds) ?? [:]
        itemRevision = try c.decodeIfPresent(Int.self, forKey: .itemRevision) ?? 1
        evidenceSummary = try c.decodeIfPresent(String.self, forKey: .evidenceSummary)
        evidencePhotoId = try c.decodeIfPresent(String.self, forKey: .evidencePhotoId)
        evidenceSourceType = try c.decodeIfPresent(String.self, forKey: .evidenceSourceType)
        confidence = try c.decodeIfPresent(Double.self, forKey: .confidence)
        reviewReasons = try c.decodeIfPresent([String].self, forKey: .reviewReasons) ?? []
        lockedByUser = try c.decodeIfPresent(Bool.self, forKey: .lockedByUser) ?? false
        remoteAttachmentIds = try c.decodeIfPresent([String].self, forKey: .remoteAttachmentIds) ?? []
    }

    var hasConflict: Bool {
        reviewReasons.contains { $0.lowercased().contains("conflict") }
    }

    var hasHazard: Bool {
        reviewReasons.contains { $0.lowercased().contains("hazard") }
    }

    var displayAnswerSummary: String? {
        if let choice = selectedChoice, !choice.isEmpty { return choice }
        if let num = numericAnswer {
            let formatted = num.truncatingRemainder(dividingBy: 1) == 0 ? String(Int(num)) : String(format: "%.1f", num)
            return unit.map { "\(formatted) \($0)" } ?? formatted
        }
        if let text = textAnswer?.trimmingCharacters(in: .whitespacesAndNewlines), !text.isEmpty {
            return text
        }
        if kind == .photo {
            let totalPhotos = Set(capturedPhotoIds + remoteAttachmentIds).count
            if totalPhotos > 0 {
                return totalPhotos == 1 ? "1 photo" : "\(totalPhotos) photos"
            }
        }
        if status == .skipped {
            return skipReason ?? "Skipped"
        }
        return nil
    }
}

struct ChecklistZone: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let title: String
    let order: Int
    var slots: [ChecklistSlot]

    var completedCount: Int {
        slots.filter { $0.status == .captured || $0.status == .verified || $0.status == .skipped }.count
    }
}

struct AuditChecklist: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let visitId: String
    let jobTypes: [JobType]
    let templateName: String
    let fetchedAt: Date
    var zones: [ChecklistZone]

    var allSlots: [ChecklistSlot] { zones.flatMap(\.slots) }

    var requiredPhotoSlots: [ChecklistSlot] {
        allSlots.filter { $0.kind == .photo && $0.required }
    }

    var completedRequiredCount: Int {
        allSlots.filter { $0.required && ($0.status == .captured || $0.status == .verified) }.count
    }

    var totalRequiredCount: Int {
        allSlots.filter(\.required).count
    }

    var completedAnyCount: Int {
        allSlots.filter { $0.status == .captured || $0.status == .verified }.count
    }
}

enum CaptureSource: String, Codable, Hashable, Sendable {
    case autoAI = "auto_ai"
    case manualCamera = "manual_camera"
    case demoPicker = "demo_picker"
}

struct CapturedPhoto: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let visitId: String
    var slotId: String?
    var detectedCategory: EquipmentCategory?
    var dynamicLabel: String?
    var description: String? = nil
    let localFilePath: String
    let capturedAt: Date
    let source: CaptureSource
    let sharpnessScore: Double?
    var syncState: SyncItemState

    /// Resolves the image file URL even if iOS rotates the app container UUID across reinstalls.
    var resolvedFileURL: URL {
        let direct = URL(fileURLWithPath: localFilePath)
        if FileManager.default.fileExists(atPath: direct.path) {
            return direct
        }
        let filename = direct.lastPathComponent
        let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? FileManager.default.temporaryDirectory
        return appSupport
            .appendingPathComponent("SiteVisitData/media", isDirectory: true)
            .appendingPathComponent(filename)
    }
}

struct AudioNote: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let visitId: String
    var zoneId: String?
    var slotId: String?
    let localFilePath: String
    let durationSeconds: TimeInterval
    let capturedAt: Date
    var transcriptPreview: String?
    var transcriptSegments: [VoiceTranscriptSegment]
    var syncState: SyncItemState

    init(
        id: String,
        visitId: String,
        zoneId: String?,
        slotId: String?,
        localFilePath: String,
        durationSeconds: TimeInterval,
        capturedAt: Date,
        transcriptPreview: String?,
        transcriptSegments: [VoiceTranscriptSegment] = [],
        syncState: SyncItemState
    ) {
        self.id = id
        self.visitId = visitId
        self.zoneId = zoneId
        self.slotId = slotId
        self.localFilePath = localFilePath
        self.durationSeconds = durationSeconds
        self.capturedAt = capturedAt
        self.transcriptPreview = transcriptPreview
        self.transcriptSegments = transcriptSegments
        self.syncState = syncState
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(String.self, forKey: .id)
        visitId = try container.decode(String.self, forKey: .visitId)
        zoneId = try container.decodeIfPresent(String.self, forKey: .zoneId)
        slotId = try container.decodeIfPresent(String.self, forKey: .slotId)
        localFilePath = try container.decode(String.self, forKey: .localFilePath)
        durationSeconds = try container.decode(TimeInterval.self, forKey: .durationSeconds)
        capturedAt = try container.decode(Date.self, forKey: .capturedAt)
        transcriptPreview = try container.decodeIfPresent(String.self, forKey: .transcriptPreview)
        transcriptSegments = try container.decodeIfPresent([VoiceTranscriptSegment].self, forKey: .transcriptSegments) ?? []
        syncState = try container.decode(SyncItemState.self, forKey: .syncState)
    }

    /// Resolves the audio file URL even if iOS rotates the app container UUID across reinstalls.
    var resolvedFileURL: URL {
        let direct = URL(fileURLWithPath: localFilePath)
        if FileManager.default.fileExists(atPath: direct.path) {
            return direct
        }
        let filename = direct.lastPathComponent
        let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? FileManager.default.temporaryDirectory
        return appSupport
            .appendingPathComponent("SiteVisitData/media", isDirectory: true)
            .appendingPathComponent(filename)
    }
}

struct OnDeviceDraftFact: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let key: String
    let value: String
    let confidence: Double
    var sourcePhotoId: String?
    let readableText: [String]
    let capturedAt: Date
    let isValidated: Bool

    init(
        id: String = UUID().uuidString,
        key: String,
        value: String,
        confidence: Double,
        sourcePhotoId: String? = nil,
        readableText: [String] = [],
        capturedAt: Date = Date(),
        isValidated: Bool = false
    ) {
        self.id = id
        self.key = key
        self.value = value
        self.confidence = confidence
        self.sourcePhotoId = sourcePhotoId
        self.readableText = readableText
        self.capturedAt = capturedAt
        self.isValidated = isValidated
    }
}

enum CaptureCoachUIState: String, Equatable, Sendable {
    case scanning
    case holdStill
    case sharp
    case autoCaptured
    case triggerAlert
    case cameraLost
}

struct AuditSessionSnapshot: Codable, Equatable, Sendable {
    let visitId: String
    var capturedPhotos: [CapturedPhoto]
    var audioNotes: [AudioNote]
    var draftFacts: [OnDeviceDraftFact]
}
