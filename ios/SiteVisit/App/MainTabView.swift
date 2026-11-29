import SwiftUI

struct MainTabView: View {
    @Bindable var container: AppContainer
    @Environment(\.scenePhase) private var scenePhase
    @State private var selectedTab: AppTab = .home
    @State private var homePath: [AppRoute] = []
    @State private var schedulePath: [AppRoute] = []
    #if DEBUG
    @State private var debugForceSignIn = DebugScreenshotMode.screen == "signin"
    @State private var debugCaptureTarget: DebugCaptureTarget?
    #endif

    var body: some View {
        TabView(selection: $selectedTab) {
            Tab(AppTab.home.title, systemImage: AppTab.home.systemImage, value: AppTab.home) {
                NavigationStack(path: $homePath) {
                    HomeView(
                        viewModel: container.visitListViewModel,
                        syncSnapshot: container.syncSnapshot
                    ) { visit in
                        container.rememberVisit(visit)
                        homePath.append(.objectDetail(visit))
                    }
                    .task {
                        await container.refreshSyncSnapshot()
                        #if DEBUG
                        if homePath.isEmpty, let preview = DebugScreenshotMode.screen {
                            await openDebugPreviewScreen(preview)
                            return
                        }
                        #endif
                        if homePath.isEmpty, let activeId = container.config.activeVisitId {
                            homePath.append(.activeAudit(visitId: activeId, initialMode: .auto))
                        }
                    }
                    .navigationDestination(for: AppRoute.self) { route in
                        destinationView(for: route, path: $homePath)
                    }
                }
            }

            Tab(AppTab.schedule.title, systemImage: AppTab.schedule.systemImage, value: AppTab.schedule) {
                NavigationStack(path: $schedulePath) {
                    ScheduleView(viewModel: container.visitListViewModel) { visit in
                        container.rememberVisit(visit)
                        schedulePath.append(.objectDetail(visit))
                    }
                    .navigationDestination(for: AppRoute.self) { route in
                        destinationView(for: route, path: $schedulePath)
                    }
                }
            }

            Tab(AppTab.settings.title, systemImage: AppTab.settings.systemImage, value: AppTab.settings) {
                TestPanelSettingsView(container: container)
            }
        }
        .tint(ReonicTheme.Colors.primaryBlue)
        .fullScreenCover(isPresented: signInPresented) {
            SignInView(container: container)
        }
        #if DEBUG
        .fullScreenCover(item: $debugCaptureTarget) { target in
            NavigationStack {
                debugCaptureView(for: target)
            }
        }
        #endif
        .task {
            // Sessions have a fixed lifetime; drop an expired one before the server has to refuse it.
            while !Task.isCancelled {
                container.validateSession()
                try? await Task.sleep(for: .seconds(30))
            }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active {
                container.validateSession()
            }
        }
    }

    private var signInPresented: Binding<Bool> {
        Binding(
            get: {
                #if DEBUG
                if debugForceSignIn { return true }
                #endif
                return container.requiresSignIn
            },
            set: { _ in }
        )
    }

    @ViewBuilder
    private func destinationView(for route: AppRoute, path: Binding<[AppRoute]>) -> some View {
        switch route {
        case .objectDetail(let visit):
            ObjectDetailDestination(
                visit: visit,
                container: container,
                onStartAudit: { checklist in
                    container.rememberChecklist(checklist)
                    container.config.activeVisitId = visit.id
                    path.wrappedValue.append(.activeAudit(visitId: visit.id, initialMode: .auto))
                }
            )

        case .activeAudit(let visitId, let initialMode, let focusSlotId):
            let session = container.auditSession(for: visitId, initialMode: initialMode)
            AuditCaptureContainerView(
                viewModel: session,
                syncSnapshot: container.syncSnapshot,
                focusSlotId: focusSlotId,
                onSaveAndExit: {
                    container.config.activeVisitId = nil
                    Task { await container.refreshSyncSnapshot() }
                    if !path.wrappedValue.isEmpty {
                        path.wrappedValue.removeLast()
                    }
                },
                onSubmitAudit: {
                    Task { await container.refreshSyncSnapshot() }
                    path.wrappedValue.append(.auditReview(visitId: visitId))
                }
            )

        case .auditReview(let visitId):
            let session = container.auditSession(for: visitId, initialMode: .manual)
            AuditReviewDestination(
                visitId: visitId,
                session: session,
                container: container,
                onBackToCapture: { focusSlot in
                    if let focusSlot {
                        session.focusStep(slotId: focusSlot)
                    }
                    if !path.wrappedValue.isEmpty {
                        path.wrappedValue.removeLast()
                    }
                },
                onResolveConflictChoice: { slotId, choice in
                    if let slotId {
                        Task { await session.updateChoice(slotId: slotId, choice: choice) }
                    }
                },
                onCompleted: { wasForcePassed, reasonLabel, note, openItemCount in
                    container.config.activeVisitId = nil
                    Task {
                        await container.visitListViewModel.refresh()
                        await container.refreshSyncSnapshot()
                    }
                    path.wrappedValue.append(
                        .auditSubmitted(
                            visitId: visitId,
                            wasForcePassed: wasForcePassed,
                            reasonLabel: reasonLabel,
                            note: note,
                            openItemCount: openItemCount
                        )
                    )
                }
            )

        case .auditSubmitted(let visitId, let wasForcePassed, let reasonLabel, let note, let openItemCount):
            let session = container.auditSession(for: visitId, initialMode: .auto)
            AuditSubmittedView(
                visit: container.visit(for: visitId),
                photoCount: submittedPhotoCount(session),
                audioCount: submittedAudioCount(session),
                syncSnapshot: container.syncSnapshot,
                wasForcePassed: wasForcePassed,
                reasonLabel: reasonLabel,
                note: note,
                openItemCount: openItemCount,
                onRefreshSync: {
                    await container.refreshSyncSnapshot()
                },
                onRetryUploads: {
                    await container.retryFailedUploads()
                },
                onNothingCaptured: {
                    session.stepNotice = "Nothing captured yet."
                    session.focusStep(slotId: nil)
                    // Pop submitted and review so the step screen is on top again.
                    for _ in 0..<2 where !path.wrappedValue.isEmpty {
                        path.wrappedValue.removeLast()
                    }
                }
            ) {
                path.wrappedValue.removeAll()
                Task { await container.visitListViewModel.refresh() }
            }
        }
    }

    /// The debug route opens the submitted screen with an empty session. With zero captures the screen
    /// resolves to `.nothingCaptured` and its task pops the whole path, which lands on Home. Report
    /// plausible counts so the screenshot shows the real screen.
    private func submittedPhotoCount(_ session: AuditSessionViewModel) -> Int {
        #if DEBUG
        if isDebugSubmittedRoute, session.capturedPhotos.isEmpty, session.audioNotes.isEmpty { return 6 }
        #endif
        return session.capturedPhotos.count
    }

    private func submittedAudioCount(_ session: AuditSessionViewModel) -> Int {
        #if DEBUG
        if isDebugSubmittedRoute, session.capturedPhotos.isEmpty, session.audioNotes.isEmpty { return 1 }
        #endif
        return session.audioNotes.count
    }

    #if DEBUG
    private var isDebugSubmittedRoute: Bool {
        let screen = DebugScreenshotMode.screen
        return screen == "submitted" || screen == "safe_to_leave"
    }

    private func openDebugPreviewScreen(_ screen: String) async {
        await container.visitListViewModel.loadVisits()
        let visit = container.visitListViewModel.visits.first(where: { $0.id == "demo-lindenweg" })
            ?? container.visitListViewModel.visits.first
        guard let visit else { return }
        container.rememberVisit(visit)
        if let checklist = try? await container.checklistService.fetchAndLockChecklist(for: visit) {
            container.rememberChecklist(checklist)
        }
        switch screen.lowercased() {
        case "schedule":
            selectedTab = .schedule
        case "settings":
            selectedTab = .settings
        case "object":
            homePath = [.objectDetail(visit)]
        case "step":
            homePath = [.activeAudit(visitId: visit.id, initialMode: .auto, focusSlotId: "meter_cabinet_open")]
        case "camera":
            // Opens the step screen, then the guided camera on top of it (simulator: calm placeholder).
            homePath = [.activeAudit(visitId: visit.id, initialMode: .auto, focusSlotId: "meter_cabinet_open")]
            let session = container.auditSession(for: visit.id, initialMode: .auto)
            try? await Task.sleep(for: .milliseconds(1500))
            session.activeSlotForCamera = session.checklist.allSlots.first { $0.id == "meter_cabinet_open" }
                ?? session.checklist.allSlots.first { $0.kind == .photo }
        case "photoreview":
            debugCaptureTarget = DebugCaptureTarget(mode: .auto, visitId: visit.id, isPhotoReview: true)
        case "auto":
            debugCaptureTarget = DebugCaptureTarget(mode: .auto, visitId: visit.id)
        case "manual":
            debugCaptureTarget = DebugCaptureTarget(mode: .manual, visitId: visit.id)
        case "gate", "review", "forcepass":
            homePath = [.auditReview(visitId: visit.id)]
        case "safe_to_leave", "submitted":
            homePath = [.auditSubmitted(visitId: visit.id, wasForcePassed: false, reasonLabel: nil, note: nil)]
        default:
            // "home" and "signin" need no navigation.
            break
        }
    }

    @ViewBuilder
    private func debugCaptureView(for target: DebugCaptureTarget) -> some View {
        let session = container.auditSession(for: target.visitId, initialMode: target.mode)
        Group {
            if target.isPhotoReview {
                DebugPhotoReviewDemo()
            } else {
                switch target.mode {
                case .auto:
                    AutoCaptureView(viewModel: session, onOpenQuickNote: {}, onSubmitAudit: {})
                case .manual:
                    ManualChecklistView(viewModel: session, focusSlotId: nil, onSubmitAudit: {})
                }
            }
        }
        .task {
            await session.loadPersistedSession()
            await session.loadPlannerRequests()
        }
    }
    #endif
}

private struct ObjectDetailDestination: View {
    let visit: VisitSummary
    let container: AppContainer
    let onStartAudit: (AuditChecklist) -> Void

    @State private var viewModel: ObjectDetailViewModel?

    var body: some View {
        Group {
            if let viewModel {
                ObjectDetailView(viewModel: viewModel) {
                    if let checklist = viewModel.checklist {
                        onStartAudit(checklist)
                    }
                }
            } else {
                ProgressView()
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(ReonicTheme.Colors.canvas)
            }
        }
        .onAppear {
            if viewModel == nil {
                viewModel = container.makeObjectDetailViewModel(for: visit)
            }
        }
    }
}

private struct AuditReviewDestination: View {
    let visitId: String
    let session: AuditSessionViewModel
    let container: AppContainer
    let onBackToCapture: (String?) -> Void
    let onResolveConflictChoice: (String?, String) -> Void
    let onCompleted: (Bool, String?, String?, Int) -> Void

    @State private var viewModel: AuditReviewViewModel?

    var body: some View {
        Group {
            if let viewModel {
                AuditReviewView(
                    viewModel: viewModel,
                    checklist: session.checklist,
                    photos: session.capturedPhotos,
                    audioNotes: session.audioNotes,
                    draftFacts: session.draftFacts,
                    onBackToCapture: onBackToCapture,
                    onResolveConflictChoice: onResolveConflictChoice,
                    onCompleted: onCompleted
                )
            } else {
                ProgressView()
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(ReonicTheme.Colors.canvas)
            }
        }
        .onAppear {
            if viewModel == nil {
                viewModel = container.makeReviewViewModel(for: visitId)
            }
        }
        #if DEBUG
        .task {
            guard DebugScreenshotMode.screen == "forcepass" else { return }
            for _ in 0..<20 {
                try? await Task.sleep(for: .milliseconds(500))
                if let review = viewModel, review.phase == .actionRequired {
                    review.isShowingForcePassSheet = true
                    return
                }
            }
        }
        #endif
    }
}
