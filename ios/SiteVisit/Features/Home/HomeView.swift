import SwiftUI

struct HomeView: View {
    @Bindable var viewModel: VisitListViewModel
    let syncSnapshot: SyncQueueSnapshot
    let onSelectVisit: (VisitSummary) -> Void

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xl) {
                headerSection

                if viewModel.isLoading && viewModel.visits.isEmpty {
                    loadingSection
                } else if let error = viewModel.errorMessage, viewModel.visits.isEmpty {
                    errorSection(message: error)
                } else if viewModel.visits.isEmpty {
                    emptySection
                } else {
                    if let error = viewModel.errorMessage {
                        inlineErrorBanner(message: error)
                    }
                    visitCardsSection
                }
            }
            .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
            .padding(.top, ReonicTheme.Spacing.md)
            // Keeps the last card clear of the floating tab bar.
            .padding(.bottom, ReonicTheme.Metrics.tabBarClearance)
        }
        .background(ReonicTheme.Colors.canvas)
        // The greeting is the screen title; the tab bar already names the tab.
        .toolbar(.hidden, for: .navigationBar)
        .refreshable {
            await viewModel.refresh()
        }
        .task {
            await viewModel.loadVisits()
        }
    }

    private var headerSection: some View {
        let visitCount = viewModel.visits.count
        let uploadCount = PendingUploads.count(in: syncSnapshot)
        return VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
            ReonicScreenHeader(
                title: "Good morning, Uwe",
                subtitle: "\(visitCount) \(visitCount == 1 ? "visit" : "visits") today"
            )

            if uploadCount > 0 {
                HStack(alignment: .firstTextBaseline, spacing: ReonicTheme.Spacing.xs) {
                    Image(systemName: "icloud.and.arrow.up")
                        .font(.subheadline.weight(.semibold))
                        .accessibilityHidden(true)
                    Text(SyncStatusFormatter.statusText(for: syncSnapshot))
                        .font(ReonicTheme.Typography.caption)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .foregroundStyle(ReonicTheme.Colors.warning)
                .accessibilityElement(children: .combine)
            }
        }
    }

    private var visitCardsSection: some View {
        LazyVStack(spacing: ReonicTheme.Spacing.md) {
            ForEach(viewModel.visits) { visit in
                Button {
                    onSelectVisit(visit)
                } label: {
                    ReonicVisitCard(visit: visit)
                }
                .buttonStyle(.reonicPressable)
            }
        }
    }

    private var loadingSection: some View {
        ReonicCard {
            HStack(spacing: ReonicTheme.Spacing.sm) {
                ProgressView()
                Text("Loading today\u{2019}s visits\u{2026}")
                    .font(ReonicTheme.Typography.body)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
            .frame(maxWidth: .infinity, minHeight: 72, alignment: .leading)
        }
        .accessibilityElement(children: .combine)
    }

    private func errorSection(message: String) -> some View {
        ReonicCard {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.md) {
                ReonicFlagRow(
                    systemImage: "exclamationmark.triangle.fill",
                    tint: ReonicTheme.Colors.danger,
                    title: "Visits did not load",
                    detail: message
                )
                ReonicPrimaryButton(title: "Try again", systemImage: "arrow.clockwise") {
                    Task { await viewModel.loadVisits() }
                }
            }
        }
    }

    private func inlineErrorBanner(message: String) -> some View {
        ReonicCard {
            HStack(alignment: .firstTextBaseline, spacing: ReonicTheme.Spacing.sm) {
                Image(systemName: "exclamationmark.triangle.fill")
                    .font(.body.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.warning)
                    .accessibilityHidden(true)
                Text(message)
                    .font(ReonicTheme.Typography.caption)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: ReonicTheme.Spacing.xs)
                Button("Try again") {
                    Task { await viewModel.refresh() }
                }
                .font(ReonicTheme.Typography.label)
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .frame(minWidth: ReonicTheme.Metrics.minTouchTarget, minHeight: ReonicTheme.Metrics.minTouchTarget)
                .buttonStyle(.reonicPressable)
            }
        }
    }

    private var emptySection: some View {
        ReonicEmptyState(systemImage: "calendar", title: "No visits today. Pull down to refresh.")
    }
}
