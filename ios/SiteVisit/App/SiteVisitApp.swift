import SwiftUI

@main
struct SiteVisitApp: App {
    @UIApplicationDelegateAdaptor(AppOrientationDelegate.self) private var orientationDelegate
    @State private var container = AppContainer()

    var body: some Scene {
        WindowGroup {
            MainTabView(container: container)
                .tint(ReonicTheme.Colors.accentIndigo)
        }
    }
}
