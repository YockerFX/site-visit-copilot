import SwiftUI

struct ScheduleView: View {
    @Bindable var viewModel: VisitListViewModel
    let onSelectVisit: (VisitSummary) -> Void

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xl) {
                ReonicScreenHeader(
                    title: "Today\u{2019}s schedule",
                    subtitle: "\(viewModel.visits.count) \(viewModel.visits.count == 1 ? "visit" : "visits")"
                )

                if viewModel.visits.isEmpty {
                    if viewModel.isLoading {
                        ProgressView()
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, ReonicTheme.Spacing.xxl)
                            .accessibilityLabel("Loading today\u{2019}s visits")
                    } else {
                        ReonicEmptyState(systemImage: "calendar", title: "No visits scheduled. Pull down to refresh.")
                    }
                } else {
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
            }
            .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
            .padding(.top, ReonicTheme.Spacing.md)
            // Keeps the last card clear of the floating tab bar.
            .padding(.bottom, ReonicTheme.Metrics.tabBarClearance)
        }
        .background(ReonicTheme.Colors.canvas)
        .toolbar(.hidden, for: .navigationBar)
        .refreshable {
            await viewModel.refresh()
        }
        .task {
            if viewModel.visits.isEmpty {
                await viewModel.loadVisits()
            }
        }
    }
}
