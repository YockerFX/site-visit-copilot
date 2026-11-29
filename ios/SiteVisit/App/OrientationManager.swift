import UIKit

/// Controls programmatic screen orientation flips (e.g. landscape finger-signature pad)
/// even when Portrait Orientation Lock is active on an iPhone.
@MainActor
final class OrientationLock {
    static let shared = OrientationLock()

    var supportedMask: UIInterfaceOrientationMask = .allButUpsideDown

    func lockLandscape() {
        supportedMask = .landscape
        requestGeometry(mask: .landscapeRight)
    }

    func restorePortrait() {
        supportedMask = .allButUpsideDown
        requestGeometry(mask: .portrait)
    }

    private func requestGeometry(mask: UIInterfaceOrientationMask) {
        guard let windowScene = UIApplication.shared.connectedScenes
            .compactMap({ $0 as? UIWindowScene })
            .first
        else { return }

        let preferences = UIWindowScene.GeometryPreferences.iOS(interfaceOrientations: mask)
        windowScene.requestGeometryUpdate(preferences) { _ in }

        for window in windowScene.windows {
            window.rootViewController?.setNeedsUpdateOfSupportedInterfaceOrientations()
        }
    }
}

final class AppOrientationDelegate: NSObject, UIApplicationDelegate {
    func application(
        _ application: UIApplication,
        supportedInterfaceOrientationsFor window: UIWindow?
    ) -> UIInterfaceOrientationMask {
        MainActor.assumeIsolated {
            OrientationLock.shared.supportedMask
        }
    }
}
