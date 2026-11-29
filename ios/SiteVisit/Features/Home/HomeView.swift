import SwiftUI
import UIKit

/// Home for a non-technical installer: one "now" card with one big button,
/// then a short list of later visits. Nothing else competes for attention.
struct HomeView: View {
    @Bindable var viewModel: VisitListViewModel
    let syncSnapshot: SyncQueueSnapshot
    let onSelectVisit: (VisitSummary) -> Void
    var onQuickVoice: (() -> Void)? = nil
    var onOpenSchedule: (() -> Void)? = nil

    private var currentVisit: VisitSummary? {
        viewModel.visits.first(where: \.isCurrentVisit) ?? viewModel.visits.first
    }

    private var laterVisits: [VisitSummary] {
        // ponytail: "HH:MM – HH:MM" strings sort chronologically; parse if formats diverge.
        viewModel.visits.filter { $0.id != currentVisit?.id }.sorted { ($0.scheduledWindow ?? "") < ($1.scheduledWindow ?? "") }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                header

                if viewModel.isLoading && viewModel.visits.isEmpty {
                    ProgressView("Loading visits…")
                        .frame(maxWidth: .infinity, minHeight: 160)
                } else if let error = viewModel.errorMessage, viewModel.visits.isEmpty {
                    errorCard(message: error)
                } else if let current = currentVisit {
                    NowVisitCard(visit: current) { onSelectVisit(current) }

                    if !laterVisits.isEmpty {
                        Text("Later today")
                            .font(ReonicTheme.Typography.section)
                            .foregroundStyle(ReonicTheme.Colors.ink)

                        VStack(spacing: 14) {
                            ForEach(laterVisits) { visit in
                                Button { onSelectVisit(visit) } label: {
                                    LaterVisitRow(visit: visit)
                                }
                                .buttonStyle(.plain)
                                .accessibilityIdentifier("home.later.\(visit.id)")
                            }
                        }
                    }
                } else {
                    Text("No visits today.")
                        .font(ReonicTheme.Typography.body)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .frame(maxWidth: .infinity, minHeight: 160)
                }
            }
            .padding(.horizontal, 20)
            .padding(.top, 20)
            .padding(.bottom, 120)
        }
        .background(ReonicTheme.Colors.fill.ignoresSafeArea())
        .toolbar(.hidden, for: .navigationBar)
        .refreshable { await viewModel.refresh() }
        .task { await viewModel.loadVisits() }
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Hello, Uwe")
                .font(ReonicTheme.Typography.largeTitle)
                .foregroundStyle(ReonicTheme.Colors.ink)
                .accessibilityIdentifier("home.greeting")
            Text(viewModel.visits.count == 1 ? "1 visit today" : "\(viewModel.visits.count) visits today")
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)
        }
    }

    private func errorCard(message: String) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            Label("Could not load visits", systemImage: "exclamationmark.triangle.fill")
                .font(ReonicTheme.Typography.headline)
                .foregroundStyle(ReonicTheme.Colors.danger)
            Text(message)
                .font(ReonicTheme.Typography.subhead)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)
            ReonicPrimaryButton(title: "Try again", systemImage: "arrow.clockwise", minHeight: 60) {
                Task { await viewModel.loadVisits() }
            }
            .accessibilityIdentifier("home.retry")
        }
        .softCard(accent: ReonicTheme.Colors.danger)
    }
}

private struct NowVisitCard: View {
    let visit: VisitSummary
    let onStart: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(visit.isCurrentVisit ? "Now" : "Next")
                .font(.subheadline.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                .textCase(.uppercase)
                .accessibilityIdentifier("home.now.label")

            Text(visit.streetAddress)
                .font(.system(size: 28, weight: .bold))
                .foregroundStyle(ReonicTheme.Colors.ink)

            Text([visit.homeownerName, visit.scheduledWindow].compactMap { $0 }.joined(separator: " · "))
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)

            if visit.openFlagsCount > 0 {
                Label(
                    visit.openFlagsCount == 1 ? "1 thing to check" : "\(visit.openFlagsCount) things to check",
                    systemImage: "exclamationmark.triangle.fill"
                )
                .font(ReonicTheme.Typography.headline)
                .foregroundStyle(ReonicTheme.Colors.warning)
                .padding(.top, 2)
            }

            ReonicPrimaryButton(title: "Open visit", systemImage: "arrow.right", minHeight: 64) {
                UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                onStart()
            }
            .accessibilityIdentifier("home.now.open")
            .padding(.top, 8)
        }
        .softCard(accent: ReonicTheme.Colors.accentIndigo)
    }
}

private struct LaterVisitRow: View {
    let visit: VisitSummary

    var body: some View {
        HStack(spacing: 14) {
            VStack(alignment: .leading, spacing: 4) {
                Text(visit.streetAddress)
                    .font(ReonicTheme.Typography.headline)
                    .foregroundStyle(ReonicTheme.Colors.ink)
                Text(visit.scheduledWindow ?? visit.city)
                    .font(ReonicTheme.Typography.subhead)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
            Spacer()
            Image(systemName: "chevron.right")
                .font(.body.weight(.semibold))
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
        }
        .frame(minHeight: 44)
        .softCard()
    }
}
