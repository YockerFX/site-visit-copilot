import SwiftUI
import UIKit

struct MainTabView: View {
    @Bindable var container: AppContainer
    @State private var selectedTab: AppTab = .home
    @State private var homePath: [AppRoute] = []
    @State private var schedulePath: [AppRoute] = []

    private var shouldShowFloatingDock: Bool {
        switch selectedTab {
        case .home:
            return homePath.isEmpty
        case .schedule:
            return schedulePath.isEmpty
        case .copilot, .settings:
            return true
        }
    }

    var body: some View {
        ZStack(alignment: .bottom) {
            TabView(selection: $selectedTab) {
                Tab(AppTab.home.title, systemImage: AppTab.home.systemImage, value: AppTab.home) {
                    NavigationStack(path: $homePath) {
                        HomeView(
                            viewModel: container.visitListViewModel,
                            syncSnapshot: container.syncSnapshot,
                            onSelectVisit: { visit in
                                container.rememberVisit(visit)
                                homePath.append(.objectDetail(visit))
                            },
                            onQuickVoice: {
                                selectedTab = .copilot
                            },
                            onOpenSchedule: {
                                selectedTab = .schedule
                            }
                        )
                        .navigationDestination(for: AppRoute.self) { route in
                            destinationView(for: route, path: $homePath)
                        }
                    }
                    .toolbar(.hidden, for: .tabBar)
                }

                Tab(AppTab.copilot.title, systemImage: AppTab.copilot.systemImage, value: AppTab.copilot) {
                    VoiceCopilotView(
                        workspace: container.voiceCopilotViewModel,
                        selectedTab: $selectedTab,
                        storage: container.storage
                    )
                    .task {
                        await container.voiceCopilotViewModel.bootstrapIfNeeded()
                    }
                    .toolbar(.hidden, for: .tabBar)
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
                    .toolbar(.hidden, for: .tabBar)
                }

                Tab(AppTab.settings.title, systemImage: AppTab.settings.systemImage, value: AppTab.settings) {
                    TestPanelSettingsView(container: container)
                        .toolbar(.hidden, for: .tabBar)
                }
            }
            .tint(ReonicTheme.Colors.accentIndigo)

            if shouldShowFloatingDock {
                floatingCapsuleDock
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }
        }
        .background(ReonicTheme.Colors.canvas)
    }

    /// Floating capsule navigation bar combining the Dribbble center-dock aesthetic
    /// with Reonic's #FAFAFC / #EDF0FF capsule tab bar and #374BE6 Indigo active pill.
    private var floatingCapsuleDock: some View {
        HStack(spacing: 4) {
            dockButton(for: .home)
            dockButton(for: .schedule)
            dockCenterCopilotButton
            dockButton(for: .settings)
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 6)
        .background(
            Capsule()
                .fill(ReonicTheme.Colors.tabBar)
        )
        .overlay(
            Capsule()
                .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
        )
        .shadow(color: ReonicTheme.Colors.accentIndigo.opacity(0.08), radius: 14, y: 6)
        .padding(.horizontal, 16)
        .padding(.bottom, 10)
    }

    private func dockButton(for tab: AppTab) -> some View {
        let isSelected = selectedTab == tab
        return Button {
            UISelectionFeedbackGenerator().selectionChanged()
            selectedTab = tab
        } label: {
            VStack(spacing: 2) {
                Image(systemName: isSelected ? filledSymbol(for: tab) : tab.systemImage)
                    .font(.system(size: 17, weight: .semibold))
                Text(tab.title)
                    .font(.system(size: 10, weight: .semibold))
                    .lineLimit(1)
            }
            .foregroundStyle(isSelected ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.textSecondary)
            .frame(maxWidth: .infinity)
            .frame(height: 46)
            .background(
                Capsule()
                    .fill(isSelected ? ReonicTheme.Colors.tabSelected : Color.clear)
            )
        }
        .buttonStyle(.plain)
        .accessibilityLabel(tab.title)
    }

    private var dockCenterCopilotButton: some View {
        let isSelected = selectedTab == .copilot
        return Button {
            UIImpactFeedbackGenerator(style: .light).impactOccurred()
            selectedTab = .copilot
        } label: {
            HStack(spacing: 5) {
                Image(systemName: isSelected ? "waveform.circle.fill" : "waveform")
                    .font(.system(size: 17, weight: .bold))
                Text(AppTab.copilot.title)
                    .font(.system(size: 12, weight: .bold))
                    .lineLimit(1)
                    .fixedSize(horizontal: true, vertical: false)
            }
            .foregroundStyle(.white)
            .padding(.horizontal, 16)
            .frame(height: 46)
            .background(
                Capsule()
                    .fill(isSelected ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.fabBlue)
            )
        }
        .layoutPriority(1)
        .buttonStyle(.plain)
        .accessibilityLabel(AppTab.copilot.title)
    }

    private func filledSymbol(for tab: AppTab) -> String {
        switch tab {
        case .home: return "house.fill"
        case .copilot: return "waveform.circle.fill"
        case .schedule: return "calendar"
        case .settings: return "gearshape.fill"
        }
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
                signatures: session.customerSignatures,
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
                    visit: container.visit(for: visitId),
                    checklist: session.checklist,
                    photos: session.capturedPhotos,
                    audioNotes: session.audioNotes,
                    draftFacts: session.draftFacts,
                    persistSignatureImage: { stepId, pngData in
                        let clientId = "sig-\(visitId)-\(stepId)-\(UUID().uuidString.prefix(8))"
                        let url = try await container.storage.writeMedia(
                            data: pngData,
                            clientId: clientId,
                            fileExtension: "png"
                        )
                        return url.path
                    },
                    onSaveSignatures: { records in
                        await session.saveCustomerSignatures(records)
                    },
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
