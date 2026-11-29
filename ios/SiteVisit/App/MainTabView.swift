import SwiftUI

struct MainTabView: View {
    @Bindable var container: AppContainer
    @State private var selectedTab: AppTab = .home
    @State private var homePath: [AppRoute] = []
    @State private var schedulePath: [AppRoute] = []

    var body: some View {
        TabView(selection: $selectedTab) {
            Tab(AppTab.home.title, systemImage: AppTab.home.systemImage, value: AppTab.home) {
                NavigationStack(path: $homePath) {
                    HomeView(
                        viewModel: container.visitListViewModel,
                        syncSnapshot: container.syncSnapshot,
                        isLiveBackend: !container.config.useMockBackend
                    ) { visit in
                        container.rememberVisit(visit)
                        homePath.append(.objectDetail(visit))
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
        #if DEBUG
        .task {
            await applyDebugLaunchRouteIfRequested()
        }
        #endif
    }

    #if DEBUG
    private func applyDebugLaunchRouteIfRequested() async {
        let env = ProcessInfo.processInfo.environment
        if let tabRaw = env["SITEVISIT_INITIAL_TAB"], let tab = AppTab(rawValue: tabRaw) {
            selectedTab = tab
        }
        if let autoVisitId = env["SITEVISIT_AUTO_OPEN_VISIT"], !autoVisitId.isEmpty {
            await container.visitListViewModel.loadVisits()
            if let visit = container.visitListViewModel.visits.first(where: { $0.id == autoVisitId }) {
                container.rememberVisit(visit)
                if env["SITEVISIT_AUTO_LAUNCH_WALKTHROUGH"] == "1" {
                    if let checklist = try? await container.checklistService.fetchAndLockChecklist(for: visit) {
                        container.rememberChecklist(checklist)
                    }
                    homePath = [.activeAudit(visitId: visit.id, initialMode: .auto)]
                } else {
                    homePath = [.objectDetail(visit)]
                }
            }
        }
    }
    #endif

    @ViewBuilder
    private func destinationView(for route: AppRoute, path: Binding<[AppRoute]>) -> some View {
        switch route {
        case .objectDetail(let visit):
            ObjectDetailDestination(
                visit: visit,
                container: container,
                onStartAudit: { checklist, mode, focusSlotId in
                    container.rememberChecklist(checklist)
                    container.requestCaptureMode(mode, for: visit.id)
                    path.wrappedValue.append(
                        .activeAudit(visitId: visit.id, initialMode: mode, focusSlotId: focusSlotId)
                    )
                },
                onOpenReview: { checklist in
                    container.rememberChecklist(checklist)
                    path.wrappedValue.append(.auditReview(visitId: visit.id))
                }
            )

        case .activeAudit(let visitId, let initialMode, let focusSlotId):
            let session = container.auditSession(for: visitId, initialMode: initialMode)
            AuditCaptureContainerView(
                viewModel: session,
                apiClient: container.config.useMockBackend ? nil : container.apiClient,
                focusSlotId: focusSlotId,
                onSaveAndExit: {
                    Task {
                        await session.finalizeBeforeSubmit()
                        await container.refreshSyncSnapshot()
                    }
                    if !path.wrappedValue.isEmpty {
                        path.wrappedValue.removeLast()
                    }
                },
                onSubmitAudit: {
                    DebugLog.log("Nav", "onSubmitAudit tapped for visit=\(visitId)")
                    Task {
                        await session.finalizeBeforeSubmit()
                        DebugLog.log("Nav", "finalizeBeforeSubmit done, refreshing sync snapshot")
                        await container.refreshSyncSnapshot()
                        DebugLog.log("Nav", "appending .auditReview for visit=\(visitId)")
                        path.wrappedValue.append(.auditReview(visitId: visitId))
                    }
                }
            )

        case .auditReview(let visitId):
            let session = container.auditSession(for: visitId, initialMode: .manual)
            AuditReviewDestination(
                visitId: visitId,
                session: session,
                container: container,
                onBackToCapture: { focusSlot in
                    let hasActiveAudit = path.wrappedValue.contains { route in
                        if case .activeAudit(let id, _, _) = route { return id == visitId }
                        return false
                    }
                    if !path.wrappedValue.isEmpty {
                        path.wrappedValue.removeLast()
                    }
                    if hasActiveAudit {
                        if let focusSlot {
                            session.switchMode(to: .manual)
                            if let slot = session.checklist.allSlots.first(where: { $0.id == focusSlot }),
                               slot.kind == .photo {
                                Task { @MainActor in
                                    try? await Task.sleep(for: .milliseconds(350))
                                    session.activeSlotForCamera = slot
                                }
                            }
                        }
                    } else {
                        let mode: CaptureMode = focusSlot != nil ? .manual : .auto
                        session.switchMode(to: mode)
                        path.wrappedValue.append(
                            .activeAudit(visitId: visitId, initialMode: mode, focusSlotId: focusSlot)
                        )
                    }
                },
                onCompleted: { wasForcePassed, reasonLabel, note in
                    Task {
                        await container.visitListViewModel.refresh()
                        await container.refreshSyncSnapshot()
                    }
                    path.wrappedValue.append(
                        .auditSubmitted(
                            visitId: visitId,
                            wasForcePassed: wasForcePassed,
                            reasonLabel: reasonLabel,
                            note: note
                        )
                    )
                }
            )

        case .auditSubmitted(let visitId, let wasForcePassed, let reasonLabel, let note):
            let counts = container.sessionCounts(for: visitId)
            AuditSubmittedView(
                visit: container.visit(for: visitId),
                photoCount: counts.photos,
                audioCount: counts.audio,
                syncSnapshot: container.syncSnapshot,
                wasForcePassed: wasForcePassed,
                reasonLabel: reasonLabel,
                note: note
            ) {
                path.wrappedValue.removeAll()
                Task { await container.visitListViewModel.refresh() }
            }
        }
    }
}

private struct ObjectDetailDestination: View {
    let visit: VisitSummary
    let container: AppContainer
    let onStartAudit: (AuditChecklist, CaptureMode, String?) -> Void
    let onOpenReview: (AuditChecklist) -> Void

    @State private var viewModel: ObjectDetailViewModel?

    var body: some View {
        Group {
            if let viewModel {
                ObjectDetailView(
                    viewModel: viewModel,
                    apiClient: container.config.useMockBackend ? nil : container.apiClient,
                    auditSessionProvider: { checklist in
                        container.rememberChecklist(checklist)
                        return container.auditSession(for: visit.id, initialMode: .manual)
                    },
                    onStartWalkthrough: {
                        if let checklist = viewModel.checklist {
                            onStartAudit(checklist, .auto, nil)
                        }
                    },
                    onCaptureSlot: { slotId in
                        if let checklist = viewModel.checklist {
                            onStartAudit(checklist, .manual, slotId)
                        }
                    },
                    onOpenReview: {
                        if let checklist = viewModel.checklist {
                            onOpenReview(checklist)
                        }
                    }
                )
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
    let onCompleted: (Bool, String?, String?) -> Void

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
        .onChange(of: viewModel?.result?.checkedAt) { _, newValue in
            guard newValue != nil else { return }
            Task {
                if let refreshed = await container.checklistService.loadPersistedChecklist(visitId: visitId) {
                    container.rememberChecklist(refreshed)
                    session.applyRefreshedChecklist(refreshed)
                }
            }
        }
    }
}
