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
                        syncSnapshot: container.syncSnapshot
                    ) { visit in
                        container.rememberVisit(visit)
                        homePath.append(.objectDetail(visit))
                    }
                    .navigationDestination(for: AppRoute.self) { route in
                        destinationView(for: route, path: $homePath)
                    }
                }
            }

            Tab(AppTab.copilot.title, systemImage: AppTab.copilot.systemImage, value: AppTab.copilot) {
                VoiceCopilotView(
                    workspace: container.voiceCopilotViewModel,
                    selectedTab: $selectedTab
                )
                .task {
                    await container.voiceCopilotViewModel.bootstrapIfNeeded()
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
                    path.wrappedValue.append(.activeAudit(visitId: visit.id, initialMode: .auto))
                },
                onOpenVoiceCopilot: {
                    selectedTab = .copilot
                }
            )

        case .activeAudit(let visitId, let initialMode, let focusSlotId):
            let session = container.auditSession(for: visitId, initialMode: initialMode)
            AuditCaptureContainerView(
                viewModel: session,
                focusSlotId: focusSlotId,
                onSaveAndExit: {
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
                        session.switchMode(to: .manual)
                        if let slot = session.checklist.allSlots.first(where: { $0.id == focusSlot }),
                           slot.kind == .photo {
                            session.activeSlotForCamera = slot
                        }
                    }
                    if !path.wrappedValue.isEmpty {
                        path.wrappedValue.removeLast()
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
            let session = container.auditSession(for: visitId, initialMode: .auto)
            AuditSubmittedView(
                visit: container.visit(for: visitId),
                photoCount: session.capturedPhotos.count,
                audioCount: session.audioNotes.count,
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
    let onStartAudit: (AuditChecklist) -> Void
    let onOpenVoiceCopilot: () -> Void

    @State private var viewModel: ObjectDetailViewModel?

    var body: some View {
        Group {
            if let viewModel {
                ObjectDetailView(
                    viewModel: viewModel,
                    onStartAudit: {
                        if let checklist = viewModel.checklist {
                            onStartAudit(checklist)
                        }
                    },
                    onOpenVoiceCopilot: onOpenVoiceCopilot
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
    }
}
