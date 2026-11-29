import SwiftUI

@main
struct SiteVisitApp: App {
    @State private var container = UITestLaunch.makeContainer()

    var body: some Scene {
        WindowGroup {
            #if DEBUG
            if ProcessInfo.processInfo.environment["SITEVISIT_DEBUG_SCREEN"] != nil {
                DebugCaptureLauncher(container: container)
            } else {
                MainTabView(container: container)
            }
            #else
            MainTabView(container: container)
            #endif
        }
    }
}

#if DEBUG
/// HACK: opens the capture screen directly so headless simulator screenshots can reach it
/// (`./ios/cli run --env SITEVISIT_DEBUG_SCREEN=capture|zonecheck`). Uses mock data only.
private struct DebugCaptureLauncher: View {
    let container: AppContainer

    @State private var visitId: String?
    @State private var loadError: String?

    var body: some View {
        NavigationStack {
            if let visitId {
                AuditCaptureContainerView(
                    viewModel: container.auditSession(for: visitId, initialMode: .auto),
                    apiClient: container.apiClient,
                    focusSlotId: nil,
                    onSaveAndExit: {},
                    onSubmitAudit: {}
                )
            } else if let loadError {
                Text(loadError)
            } else {
                ProgressView()
            }
        }
        .task {
            do {
                let visits = try await container.mockService.fetchVisits()
                guard let visit = visits.first(where: { $0.id == "demo-lindenweg" }) ?? visits.first else {
                    loadError = "No mock visits"
                    return
                }
                container.rememberVisit(visit)
                container.rememberChecklist(try await container.mockService.fetchAndLockChecklist(for: visit))
                visitId = visit.id
            } catch {
                loadError = error.localizedDescription
            }
        }
    }
}
#endif
