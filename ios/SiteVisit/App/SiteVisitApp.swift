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
/// (`./ios/cli run --env SITEVISIT_DEBUG_SCREEN=capture|zonecheck|camera|photoreview`). Uses mock data only.
private struct DebugCaptureLauncher: View {
    let container: AppContainer

    @State private var visitId: String?
    @State private var loadError: String?

    private let screen = ProcessInfo.processInfo.environment["SITEVISIT_DEBUG_SCREEN"] ?? "capture"

    @ViewBuilder
    private func debugScreen(visitId: String) -> some View {
        let session = container.auditSession(for: visitId, initialMode: .auto)
        if screen == "photoreview" {
            DebugPhotoReviewDemo()
        } else if screen == "camera",
                  let slot = session.checklist.allSlots.first(where: { $0.kind == .photo }) {
            GuidedCameraView(slot: slot, viewModel: session)
        } else {
            AuditCaptureContainerView(
                viewModel: session,
                apiClient: container.apiClient,
                focusSlotId: nil,
                onSaveAndExit: {},
                onSubmitAudit: {}
            )
        }
    }

    var body: some View {
        NavigationStack {
            if let visitId {
                debugScreen(visitId: visitId)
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
