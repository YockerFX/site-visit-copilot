import SwiftUI

/// Visit start screen: who, where, what to watch out for, one big start button.
struct ObjectDetailView: View {
    @Bindable var viewModel: ObjectDetailViewModel
    let onStartAudit: () -> Void
    var onOpenVoiceCopilot: (() -> Void)? = nil
    @Environment(\.dismiss) private var dismiss

    private var watchOuts: [PriorRiskHint] { viewModel.brief?.priorRiskHints ?? [] }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                backButton
                header
                if !watchOuts.isEmpty { watchOutCard }
                checklistState
            }
            .padding(.horizontal, 20)
            .padding(.top, 10)
            .padding(.bottom, 32)
        }
        .background(ReonicTheme.Colors.fill.ignoresSafeArea())
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbar(.hidden, for: .tabBar)
        .safeAreaInset(edge: .bottom) { bottomBar }
        .task { await viewModel.load() }
    }

    private var backButton: some View {
        Button { dismiss() } label: {
            Label("Back", systemImage: "chevron.left")
                .font(ReonicTheme.Typography.headline)
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                .frame(minHeight: 44)
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("detail.back")
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(viewModel.visit.streetAddress)
                .accessibilityIdentifier("detail.address")
                .font(ReonicTheme.Typography.largeTitle)
                .foregroundStyle(ReonicTheme.Colors.ink)
                .fixedSize(horizontal: false, vertical: true)
            Text([viewModel.visit.homeownerName, viewModel.visit.scheduledWindow].compactMap { $0 }.joined(separator: " · "))
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)
            Text((viewModel.brief?.jobTypes ?? viewModel.visit.jobTypes).map(\.displayName).joined(separator: " + "))
                .font(ReonicTheme.Typography.headline)
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
        }
    }

    // ponytail: titles only; norm refs and cost deltas live in the backoffice, not on site.
    private var watchOutCard: some View {
        VStack(alignment: .leading, spacing: 14) {
            Label("Watch out", systemImage: "exclamationmark.triangle.fill")
                .font(ReonicTheme.Typography.section)
                .foregroundStyle(ReonicTheme.Colors.warning)
            ForEach(watchOuts) { hint in
                HStack(alignment: .top, spacing: 10) {
                    Circle()
                        .fill(ReonicTheme.Colors.warning)
                        .frame(width: 8, height: 8)
                        .padding(.top, 8)
                    Text(hint.title)
                        .font(ReonicTheme.Typography.body)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
        .softCard(accent: ReonicTheme.Colors.warning)
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("detail.watchOut")
    }

    @ViewBuilder
    private var checklistState: some View {
        if viewModel.isLoadingChecklist {
            HStack(spacing: 10) {
                ProgressView()
                Text("Preparing checklist…")
                    .font(ReonicTheme.Typography.subhead)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
        } else if let checklist = viewModel.checklist {
            Label(
                "\(checklist.completedRequiredCount) of \(checklist.totalRequiredCount) done · works offline",
                systemImage: "checkmark.circle.fill"
            )
            .accessibilityIdentifier("detail.progress")
            .font(ReonicTheme.Typography.subhead)
            .foregroundStyle(ReonicTheme.Colors.success)
        } else if let error = viewModel.errorMessage {
            VStack(alignment: .leading, spacing: 12) {
                Text(error)
                    .font(ReonicTheme.Typography.subhead)
                    .foregroundStyle(ReonicTheme.Colors.danger)
                ReonicSecondaryButton(title: "Try again", systemImage: "arrow.clockwise") {
                    Task { await viewModel.retryChecklistLoad() }
                }
            }
            .softCard(accent: ReonicTheme.Colors.danger)
        }
    }

    private var bottomBar: some View {
        HStack(spacing: 12) {
            ReonicPrimaryButton(
                title: viewModel.hasExistingProgress ? "Continue visit" : "Start visit",
                systemImage: "camera.fill",
                minHeight: 64,
                isLoading: viewModel.isLoadingChecklist,
                isDisabled: !viewModel.canStartAudit,
                action: onStartAudit
            )
            .accessibilityIdentifier("detail.start")
            if let onOpenVoiceCopilot {
                Button(action: onOpenVoiceCopilot) {
                    Image(systemName: "mic.fill")
                        .font(.title2.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                        .frame(width: 64, height: 64)
                        .background(Circle().fill(ReonicTheme.Colors.accentIndigoTint))
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Talk to assistant")
                .accessibilityIdentifier("detail.mic")
            }
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 12)
        .background(ReonicTheme.Colors.fill)
    }
}
