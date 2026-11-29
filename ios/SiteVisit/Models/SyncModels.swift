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
    let uploadedCount: Int
    let lastSyncedAt: Date?
    let lastFailureReason: String?

    init(
        isOnline: Bool,
        pendingCount: Int,
        syncingCount: Int,
        failedCount: Int,
        uploadedCount: Int = 0,
        lastSyncedAt: Date?,
        lastFailureReason: String? = nil
    ) {
        self.isOnline = isOnline
        self.pendingCount = pendingCount
        self.syncingCount = syncingCount
        self.failedCount = failedCount
        self.uploadedCount = uploadedCount
        self.lastSyncedAt = lastSyncedAt
        self.lastFailureReason = lastFailureReason
    }

    static let idle = SyncQueueSnapshot(
        isOnline: true,
        pendingCount: 0,
        syncingCount: 0,
        failedCount: 0,
        uploadedCount: 0,
        lastSyncedAt: nil,
        lastFailureReason: nil
    )
}

enum SyncStatusFormatter {
    static func statusText(for snapshot: SyncQueueSnapshot) -> String {
        if snapshot.syncingCount > 0 {
            return "Sending"
        }
        if snapshot.failedCount > 0 {
            let reason = snapshot.lastFailureReason?.trimmingCharacters(in: .whitespacesAndNewlines)
            let displayReason = (reason?.isEmpty == false) ? reason! : "Check your connection"
            return "Not sent: \(displayReason)"
        }
        if snapshot.pendingCount > 0 {
            return "Waiting to send (\(snapshot.pendingCount))"
        }
        if snapshot.uploadedCount > 0 || snapshot.lastSyncedAt != nil {
            return "Sent"
        }
        return "Nothing waiting to send"
    }

    static func itemStatusText(for state: SyncItemState, failureReason: String? = nil) -> String {
        switch state {
        case .capturedOffline:
            return "Waiting to send (1)"
        case .syncing:
            return "Sending"
        case .synced:
            return "Sent"
        case .failed:
            let reason = failureReason?.trimmingCharacters(in: .whitespacesAndNewlines)
            let displayReason = (reason?.isEmpty == false) ? reason! : "Check your connection"
            return "Not sent: \(displayReason)"
        }
    }
}

enum OnDeviceAIEnginePreference: String, Codable, CaseIterable, Identifiable, Hashable, Sendable {
    case auto
    case appleVisionOCR = "apple_vision_ocr"
    case gemmaLiteRT = "gemma_litert"
    case mock

    var id: String { rawValue }

    var label: String {
        switch self {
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
