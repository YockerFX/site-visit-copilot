#if DEBUG
import Foundation

/// Debug-only hook for scripted screenshots: launch with `-uiScreen <name>`
/// (or the SITEVISIT_PREVIEW_SCREEN environment variable) to open a screen directly.
enum DebugScreenshotMode {
    static var screen: String? {
        if let value = UserDefaults.standard.string(forKey: "uiScreen"), !value.isEmpty {
            return value.lowercased()
        }
        if let value = ProcessInfo.processInfo.environment["SITEVISIT_PREVIEW_SCREEN"], !value.isEmpty {
            return value.lowercased()
        }
        return nil
    }
}

struct DebugCaptureTarget: Identifiable {
    let mode: CaptureMode
    let visitId: String
    /// Opens the photo review demo instead of a capture screen.
    var isPhotoReview = false

    var id: String { "\(mode.rawValue)-\(visitId)-\(isPhotoReview)" }
}
#endif
