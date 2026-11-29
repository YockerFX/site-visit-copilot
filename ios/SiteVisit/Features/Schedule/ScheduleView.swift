import SwiftUI

struct ScheduleView: View {
    @Bindable var viewModel: VisitListViewModel
    let onSelectVisit: (VisitSummary) -> Void

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                Text("Today's Schedule")
                    .font(.title2.weight(.bold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                if viewModel.visits.isEmpty {
                    ReonicAccentCard {
                        Text("No appointments loaded yet.")
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                } else {
                    ForEach(viewModel.visits) { visit in
                        Button {
                            onSelectVisit(visit)
                        } label: {
                            ReonicAccentCard(
                                accentColor: visit.isCurrentVisit
                                    ? ReonicTheme.Colors.accentIndigo
                                    : ReonicTheme.Colors.primaryBlue
                            ) {
                                HStack(spacing: 12) {
                                    VStack(alignment: .leading, spacing: 4) {
                                        Text(visit.scheduledWindow ?? "Unscheduled")
                                            .font(.caption.weight(.bold))
                                            .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                                        Text(visit.streetAddress)
                                            .font(.headline)
                                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                        Text(visit.fullAddressLine)
                                            .font(.footnote)
                                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                    }
                                    Spacer()
                                    StatusBadge.forVisitStatus(visit.status)
                                }
                            }
                        }
                        .buttonStyle(.plain)
                        .accessibilityIdentifier("schedule.visit.\(visit.id)")
                    }
                }
            }
            .padding(16)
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
