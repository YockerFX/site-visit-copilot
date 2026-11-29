import Foundation

enum SyncItemState: String, Codable, Hashable, Sendable {
    case capturedOffline = "captured_offline"
    case syncing
    case synced
    case failed
}

struct SyncQueueSnapshot: Equatable, Sendable {
    let isOnline: Bool
    let pendingCount: Int
    let syncingCount: Int
    let failedCount: Int
    let lastSyncedAt: Date?

    static let idle = SyncQueueSnapshot(
        isOnline: true,
        pendingCount: 0,
        syncingCount: 0,
        failedCount: 0,
        lastSyncedAt: nil
    )
}

enum OnDeviceAIEnginePreference: String, Codable, CaseIterable, Identifiable, Hashable, Sendable {
    case off
    case auto
    case appleVisionOCR = "apple_vision_ocr"
    case gemmaLiteRT = "gemma_litert"
    case mock

    var id: String { rawValue }

    var label: String {
        switch self {
        case .off: return "Off (Backend Vision Primary)"
        case .auto: return "Auto (Gemma -> Vision OCR)"
        case .appleVisionOCR: return "Apple Vision OCR"
        case .gemmaLiteRT: return "Gemma 4 E2B (LiteRT-LM)"
        case .mock: return "Mock Detector (Demo)"
        }
    }
}

struct VisionRecognitionResult: Equatable, Sendable {
    let matchedSlotId: String?
    let isSiteEvidence: Bool
    let dynamicSubject: String?
    let category: EquipmentCategory
    let confidence: Double
    let summary: String?
    let draftFacts: [OnDeviceDraftFact]
    let readableText: [String]
    let latencyMilliseconds: Int
    let engineName: String

    init(
        matchedSlotId: String? = nil,
        isSiteEvidence: Bool = false,
        dynamicSubject: String? = nil,
        category: EquipmentCategory,
        confidence: Double,
        summary: String? = nil,
        draftFacts: [OnDeviceDraftFact],
        readableText: [String],
        latencyMilliseconds: Int,
        engineName: String
    ) {
        self.matchedSlotId = matchedSlotId
        self.isSiteEvidence = isSiteEvidence
        self.dynamicSubject = dynamicSubject
        self.category = category
        self.confidence = confidence
        self.summary = summary
        self.draftFacts = draftFacts
        self.readableText = readableText
        self.latencyMilliseconds = latencyMilliseconds
        self.engineName = engineName
    }

    static func empty(engineName: String, latencyMilliseconds: Int = 0) -> VisionRecognitionResult {
        VisionRecognitionResult(
            matchedSlotId: nil,
            isSiteEvidence: false,
            dynamicSubject: nil,
            category: .other,
            confidence: 0,
            summary: nil,
            draftFacts: [],
            readableText: [],
            latencyMilliseconds: latencyMilliseconds,
            engineName: engineName
        )
    }
}
