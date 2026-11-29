import Foundation

/// One status line under the framing guide: plain words plus an icon, never colour alone.
struct CameraStatus: Equatable, Sendable {
    let text: String
    let systemImage: String
    /// True when tapping the line should restart the camera.
    let isRetryable: Bool

    init(text: String, systemImage: String, isRetryable: Bool = false) {
        self.text = text
        self.systemImage = systemImage
        self.isRetryable = isRetryable
    }
}

enum CameraStatusMapper {
    static let manualModeText = "Manual mode. Tap the shutter."

    /// "Point at the meter cabinet", or a neutral phrase when the step has no target category.
    static func pointPhrase(for slot: ChecklistSlot?) -> String {
        guard let category = slot?.targetCategory, category != .other else {
            return "Point at what the step asks for"
        }
        return "Point at the \(category.displayName.lowercased())"
    }

    static func status(
        aiState: CaptureCoachUIState,
        autoSnapEnabled: Bool,
        autoSnapAvailable: Bool,
        cameraDenied: Bool,
        pointPhrase: String
    ) -> CameraStatus {
        if cameraDenied {
            return CameraStatus(text: "Camera is off. Turn on camera access in iPhone Settings.", systemImage: "video.slash.fill")
        }
        if aiState == .cameraLost {
            return CameraStatus(text: "Camera stopped. Tap to try again.", systemImage: "video.slash.fill", isRetryable: true)
        }
        if !autoSnapEnabled || !autoSnapAvailable {
            return CameraStatus(text: manualModeText, systemImage: "hand.tap.fill")
        }
        switch aiState {
        case .scanning, .triggerAlert:
            return CameraStatus(text: pointPhrase, systemImage: "viewfinder")
        case .holdStill:
            return CameraStatus(text: "Hold still", systemImage: "hand.raised.fill")
        case .sharp:
            return CameraStatus(text: "Clear view, taking photo", systemImage: "scope")
        case .autoCaptured:
            return CameraStatus(text: "Photo taken", systemImage: "checkmark.circle.fill")
        case .cameraLost:
            return CameraStatus(text: "Camera stopped. Tap to try again.", systemImage: "video.slash.fill", isRetryable: true)
        }
    }
}

/// A photo that has been taken (by hand or automatically) and waits for "Use photo". Nothing is saved yet.
struct CameraReview: Equatable, Sendable {
    enum Origin: Equatable, Sendable {
        case manual
        case auto
    }

    let jpegData: Data
    let slotId: String?
    let origin: Origin
    let category: EquipmentCategory?
    let subjectLabel: String?
    let sharpness: Double
    let facts: [OnDeviceDraftFact]
    let decision: PostShotDecision

    var passedQuality: Bool { decision.passed }
    var canKeepAnyway: Bool { decision.canKeepAnyway }
}

enum CameraReviewFormatter {
    static let sharpText = "Sharp and readable"
    static let fallbackRetakeText = "Photo is not clear enough. Retake it."

    static func qualityText(for decision: PostShotDecision) -> String {
        decision.passed ? sharpText : (decision.message ?? fallbackRetakeText)
    }

    private static let knownLabels: [String: String] = [
        "meter_cabinet.meter_type": "Meter",
        "meter_cabinet.age_class": "Meter age",
        "meter_cabinet.fuse_type": "Fuse type",
        "house_connection.main_fuse_a": "Main fuse (A)",
        "heating.type": "Heating type"
    ]

    /// "Meter: Ferraris". Skips empty values, flags and notes; at most `limit` lines.
    static func quickFacts(_ facts: [OnDeviceDraftFact], limit: Int = 3) -> [String] {
        var lines: [String] = []
        for fact in facts {
            let value = fact.value.trimmingCharacters(in: .whitespacesAndNewlines)
            if value.isEmpty || fact.key.hasSuffix("_captured") || fact.key == "visit.quick_note" {
                continue
            }
            let label = knownLabels[fact.key] ?? prettify(fact.key.components(separatedBy: ".").last ?? fact.key)
            lines.append("\(label): \(prettify(value, lowercaseRest: false))")
            if lines.count == limit { break }
        }
        return lines
    }

    /// "age_class" becomes "Age class", "ferraris" becomes "Ferraris".
    static func prettify(_ raw: String, lowercaseRest: Bool = true) -> String {
        let spaced = raw.replacingOccurrences(of: "_", with: " ")
        guard let first = spaced.first else { return spaced }
        let rest = String(spaced.dropFirst())
        return String(first).uppercased() + (lowercaseRest ? rest.lowercased() : rest)
    }
}
