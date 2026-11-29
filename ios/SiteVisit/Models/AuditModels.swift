import Foundation

enum CaptureMode: String, Codable, CaseIterable, Identifiable, Hashable, Sendable {
    case auto
    case manual

    var id: String { rawValue }
    var title: String { self == .auto ? "Auto" : "Manual" }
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
    let sourcePhotoId: String?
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
    var customerSignatures: [StepSignatureRecord]

    init(
        visitId: String,
        capturedPhotos: [CapturedPhoto],
        audioNotes: [AudioNote],
        draftFacts: [OnDeviceDraftFact],
        customerSignatures: [StepSignatureRecord] = []
    ) {
        self.visitId = visitId
        self.capturedPhotos = capturedPhotos
        self.audioNotes = audioNotes
        self.draftFacts = draftFacts
        self.customerSignatures = customerSignatures
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        visitId = try container.decode(String.self, forKey: .visitId)
        capturedPhotos = try container.decode([CapturedPhoto].self, forKey: .capturedPhotos)
        audioNotes = try container.decode([AudioNote].self, forKey: .audioNotes)
        draftFacts = try container.decode([OnDeviceDraftFact].self, forKey: .draftFacts)
        customerSignatures = try container.decodeIfPresent([StepSignatureRecord].self, forKey: .customerSignatures) ?? []
    }
}
