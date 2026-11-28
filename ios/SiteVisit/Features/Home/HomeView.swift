import SwiftUI

struct HomeView: View {
    @Bindable var viewModel: VisitListViewModel
    let syncSnapshot: SyncQueueSnapshot
    let onSelectVisit: (VisitSummary) -> Void

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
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
            .padding(.horizontal, 16)
            .padding(.top, 12)
            .padding(.bottom, 28)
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
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .center, spacing: 12) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Good morning, Uwe")
                        .font(.title2.weight(.bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Text("\(viewModel.visits.count) visits assigned today")
                        .font(.subheadline)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
                Spacer(minLength: 8)
                SyncStatusPill(snapshot: syncSnapshot)
            }
            DomainAccentBar()
        }
    }

    private var visitCardsSection: some View {
        LazyVStack(spacing: 14) {
            ForEach(viewModel.visits) { visit in
                Button {
                    onSelectVisit(visit)
                } label: {
                    VisitRowCard(visit: visit)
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
                Text("Pull down to refresh or switch backend mode in Test Panel.")
                    .font(.subheadline)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .multilineTextAlignment(.center)
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 20)
        }
    }
}

private struct VisitRowCard: View {
    let visit: VisitSummary

    var body: some View {
        ReonicAccentCard(accentColor: stripeColor) {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .top, spacing: 8) {
                    VStack(alignment: .leading, spacing: 3) {
                        Text(visit.streetAddress)
                            .font(.system(size: 18, weight: .bold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .fixedSize(horizontal: false, vertical: true)

                        Text(subtitleText)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }

                    Spacer(minLength: 8)

                    VStack(alignment: .trailing, spacing: 4) {
                        if visit.isCurrentVisit {
                            Text("NOW")
                                .font(.caption2.weight(.bold))
                                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                                .padding(.horizontal, 8)
                                .padding(.vertical, 4)
                                .background(Capsule().fill(ReonicTheme.Colors.accentIndigoTint))
                        }
                        if let window = visit.scheduledWindow {
                            Text(window)
                                .font(.caption.weight(.medium))
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        }
                    }
                }

                JobTypeTagRow(jobTypes: visit.jobTypes)

                Text(visit.jobDescription)
                    .font(.subheadline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)

                HStack(spacing: 8) {
                    StatusBadge.forVisitStatus(visit.status)

                    if visit.openFlagsCount > 0 {
                        StatusBadge(
                            title: "\(visit.openFlagsCount) Watch-Outs",
                            systemImage: "flag.fill",
                            foreground: ReonicTheme.Colors.warning,
                            background: ReonicTheme.Colors.warningTint
                        )
                    }

                    Spacer()

                    Image(systemName: "chevron.right")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .accessibilityHidden(true)
                }
                .accessibilityElement(children: .combine)
            }
            .frame(minHeight: 88, alignment: .leading)
        }
    }

    private var subtitleText: String {
        if let homeowner = visit.homeownerName, !homeowner.isEmpty {
            return "\(visit.fullAddressLine) • \(homeowner)"
        }
        return visit.fullAddressLine
    }

    private var stripeColor: Color {
        if visit.isCurrentVisit {
            return ReonicTheme.Colors.accentIndigo
        }
        switch visit.status {
        case .needsFollowUp:
            return ReonicTheme.Colors.warning
        case .submitted, .forcePassed:
            return ReonicTheme.Colors.success
        case .inProgress, .notStarted:
            return ReonicTheme.Colors.primaryBlue
        }
    }
}
