import SwiftUI

struct HomeView: View {
    @Bindable var viewModel: VisitListViewModel
    let syncSnapshot: SyncQueueSnapshot
    let onSelectVisit: (VisitSummary) -> Void

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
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
            .padding(.horizontal, 20)
            .padding(.top, 8)
            // Keeps the last card clear of the floating tab bar.
            .padding(.bottom, 40)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationTitle("Home")
        .navigationBarTitleDisplayMode(.inline)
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
        return VStack(alignment: .leading, spacing: 6) {
            Text("Good morning, Uwe")
                .font(.title2.weight(.semibold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
            Text("\(visitCount) \(visitCount == 1 ? "visit" : "visits") today")
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)

            if uploadCount > 0 {
                HStack(spacing: 6) {
                    Image(systemName: "icloud.and.arrow.up")
                        .font(.subheadline.weight(.semibold))
                        .accessibilityHidden(true)
                    Text(SyncStatusFormatter.statusText(for: syncSnapshot))
                        .font(ReonicTheme.Typography.caption)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .foregroundStyle(ReonicTheme.Colors.warning)
                .padding(.top, 2)
                .accessibilityElement(children: .combine)
            }
        }
    }

    private var visitCardsSection: some View {
        LazyVStack(spacing: 16) {
            ForEach(viewModel.visits) { visit in
                Button {
                    onSelectVisit(visit)
                } label: {
                    ReonicVisitCard(visit: visit)
                }
                .buttonStyle(.plain)
            }
        }
    }

    private var loadingSection: some View {
        ReonicAccentCard {
            HStack(spacing: 12) {
                ProgressView()
                Text("Loading today's visits...")
                    .font(.body.weight(.medium))
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
            .frame(maxWidth: .infinity, minHeight: 72, alignment: .leading)
        }
    }

    private func errorSection(message: String) -> some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.danger) {
            VStack(alignment: .leading, spacing: 12) {
                Label("Could not load visits", systemImage: "exclamationmark.triangle.fill")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.danger)
                Text(message)
                    .font(.subheadline)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                ReonicPrimaryButton(title: "Retry", systemImage: "arrow.clockwise") {
                    Task { await viewModel.loadVisits() }
                }
            }
        }
    }

    private func inlineErrorBanner(message: String) -> some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.warning, backgroundColor: ReonicTheme.Colors.warningTint) {
            HStack(spacing: 10) {
                Image(systemName: "exclamationmark.triangle.fill")
                    .foregroundStyle(ReonicTheme.Colors.warning)
                Text(message)
                    .font(.footnote.weight(.medium))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Spacer()
                Button("Retry") {
                    Task { await viewModel.refresh() }
                }
                .font(.footnote.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.primaryBlue)
            }
        }
    }

    private var emptySection: some View {
        ReonicAccentCard {
            VStack(spacing: 12) {
                Image(systemName: "house")
                    .font(.largeTitle)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                Text("No Visits Scheduled")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Text("Pull down to refresh, or check the connection in Settings.")
                    .font(.subheadline)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .multilineTextAlignment(.center)
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 20)
        }
    }
}
