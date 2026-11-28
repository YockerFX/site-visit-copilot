import SwiftUI

@main
struct SiteVisitApp: App {
    @State private var container = AppContainer()

    var body: some Scene {
        WindowGroup {
            MainTabView(container: container)
        }
    }
}
