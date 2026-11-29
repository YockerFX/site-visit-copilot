import SwiftUI

struct ScheduleView: View {
    @Bindable var viewModel: VisitListViewModel
    let onSelectVisit: (VisitSummary) -> Void

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                VStack(alignment: .leading, spacing: 6) {
                    Text("Today's schedule")
                        .font(.title2.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Text("\(viewModel.visits.count) \(viewModel.visits.count == 1 ? "visit" : "visits")")
                        .font(ReonicTheme.Typography.body)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }

                if viewModel.visits.isEmpty {
                    ReonicCard(padding: 18) {
                        Text("No appointments loaded yet.")
                            .font(ReonicTheme.Typography.body)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                } else {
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
            }
            .padding(.horizontal, 20)
            .padding(.top, 8)
            // Keeps the last card clear of the floating tab bar.
            .padding(.bottom, 40)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationTitle("Schedule")
        .navigationBarTitleDisplayMode(.inline)
        .task {
            if viewModel.visits.isEmpty {
                await viewModel.loadVisits()
            }
        }
    }
}
