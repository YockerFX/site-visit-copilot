import SwiftUI

struct HomeView: View {
    @Bindable var viewModel: VisitListViewModel
    let syncSnapshot: SyncQueueSnapshot
    var isLiveBackend: Bool = false
    let onSelectVisit: (VisitSummary) -> Void

    private var todayVisits: [VisitSummary] {
        let cal = Calendar.current
        let today = cal.startOfDay(for: Date())
        let matching = viewModel.visits.filter { cal.isDate($0.scheduledDayDate, inSameDayAs: today) }
        return matching.isEmpty ? viewModel.visits : matching
    }

    private var featuredVisit: VisitSummary? {
        todayVisits.first(where: { $0.isCurrentVisit })
            ?? todayVisits.first(where: { $0.status != .submitted && $0.status != .forcePassed })
            ?? todayVisits.first
    }

    private var remainingTodayVisits: [VisitSummary] {
        guard let featuredId = featuredVisit?.id else { return [] }
        // "HH:MM – HH:MM" windows sort chronologically as strings (same rule as ScheduleView).
        return todayVisits
            .filter { $0.id != featuredId }
            .sorted { ($0.scheduledWindow ?? "99:99") < ($1.scheduledWindow ?? "99:99") }
    }

    private var todayDateLabel: String {
        let formatter = DateFormatter()
        formatter.dateFormat = "EEEE, MMM d"
        return formatter.string(from: Date())
    }

    var body: some View {
        List {
            if let errorMessage = viewModel.errorMessage {
                Section {
                    HStack(spacing: 12) {
                        Image(systemName: "wifi.exclamationmark")
                            .foregroundStyle(ReonicTheme.Colors.warning)
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Connection issue")
                                .font(.subheadline.weight(.semibold))
                            Text(errorMessage)
                                .font(.footnote)
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                .lineLimit(2)
                        }
                        Spacer()
                        Button("Retry") {
                            Task { await viewModel.refresh() }
                        }
                        .font(.subheadline.weight(.semibold))
                        .buttonStyle(.bordered)
                        .accessibilityIdentifier("home.retry")
                    }
                    .padding(.vertical, 4)
                }
            }

            if !syncSnapshot.isOnline || syncSnapshot.pendingCount > 0 || syncSnapshot.failedCount > 0 {
                Section {
                    HStack(spacing: 10) {
                        Image(systemName: syncSnapshot.isOnline ? "arrow.triangle.2.circlepath" : "wifi.slash")
                            .foregroundStyle(syncSnapshot.isOnline ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.warning)
                        Text(syncBannerMessage)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }
            }

            if viewModel.isLoading && viewModel.visits.isEmpty {
                Section {
                    HStack {
                        Spacer()
                        ProgressView("Loading visits...")
                            .padding(.vertical, 32)
                        Spacer()
                    }
                }
                .listRowBackground(Color.clear)
            } else if let featured = featuredVisit {
                Section {
                    FeaturedVisitTile(visit: featured) {
                        onSelectVisit(featured)
                    }
                    .listRowInsets(EdgeInsets(top: 16, leading: 16, bottom: 16, trailing: 16))
                } header: {
                    Text(todayDateLabel)
                        .font(.subheadline.weight(.medium))
                        .textCase(nil)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }

                if !remainingTodayVisits.isEmpty {
                    Section("Later Today") {
                        ForEach(remainingTodayVisits) { visit in
                            Button {
                                onSelectVisit(visit)
                            } label: {
                                CompactVisitRow(visit: visit)
                            }
                            .buttonStyle(.plain)
                            .accessibilityIdentifier("home.later.\(visit.id)")
                        }
                    }
                }
            } else {
                Section {
                    ContentUnavailableView(
                        "No Visits Today",
                        systemImage: "calendar",
                        description: Text("Pull down to refresh or open Schedule to inspect other days.")
                    )
                    .padding(.vertical, 24)
                }
                .listRowBackground(Color.clear)
            }
        }
        .listStyle(.insetGrouped)
        .navigationTitle("Today")
        .navigationBarTitleDisplayMode(.large)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                if isLiveBackend {
                    Image(systemName: "checkmark.icloud")
                        .font(.subheadline)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .accessibilityLabel("Connected to live backend")
                }
            }
        }
        .refreshable {
            await viewModel.refresh()
        }
        .task {
            if viewModel.visits.isEmpty {
                await viewModel.loadVisits()
            }
        }
    }

    private var syncBannerMessage: String {
        if !syncSnapshot.isOnline {
            return "Offline — captures save locally and sync automatically."
        }
        if syncSnapshot.failedCount > 0 {
            return "\(syncSnapshot.failedCount) item(s) waiting to retry upload."
        }
        return "\(syncSnapshot.pendingCount) item(s) uploading to office."
    }
}

private struct FeaturedVisitTile: View {
    let visit: VisitSummary
    let onOpen: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .firstTextBaseline) {
                Text(visit.scheduledWindow ?? "Active Visit")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                Spacer()
                StatusIndicatorLabel.forVisit(visit.status)
            }

            VStack(alignment: .leading, spacing: 4) {
                Text(visit.streetAddress)
                    .font(.title2.weight(.bold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                Text(secondaryLine)
                    .font(.subheadline)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .lineLimit(1)
            }

            if !visit.jobTypes.isEmpty {
                ReonicBadgeRow(items: visit.jobTypes.map { ReonicBadgeItem(jobType: $0) })
            }

            if visit.openFlagsCount > 0 {
                HStack(spacing: 6) {
                    Image(systemName: "exclamationmark.triangle.fill")
                        .font(.subheadline)
                        .foregroundStyle(ReonicTheme.Colors.warning)
                    Text(visit.openFlagsCount == 1 ? "1 item needs review" : "\(visit.openFlagsCount) items need review")
                        .font(.subheadline.weight(.medium))
                        .foregroundStyle(ReonicTheme.Colors.warning)
                }
            } else if visit.totalItems > 0 && visit.filledItems > 0 {
                ProgressView(value: Double(visit.filledItems), total: Double(visit.totalItems))
                    .tint(ReonicTheme.Colors.primaryBlue)
            }

            ReonicPrimaryButton(
                title: visit.status == .notStarted ? "Open Visit" : "Continue Visit",
                systemImage: "arrow.right",
                action: onOpen
            )
            .accessibilityIdentifier("home.now.open")
            .padding(.top, 2)
        }
    }

    private var secondaryLine: String {
        [visit.homeownerName, visit.fullAddressLine]
            .compactMap { $0 }
            .filter { !$0.isEmpty }
            .joined(separator: " · ")
    }
}

private struct CompactVisitRow: View {
    let visit: VisitSummary

    var body: some View {
        HStack(spacing: 12) {
            RoundedRectangle(cornerRadius: 2)
                .fill(accentColor)
                .frame(width: 3, height: 40)

            VStack(alignment: .leading, spacing: 3) {
                Text(visit.streetAddress)
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(1)

                Text(subtitle)
                    .font(.subheadline)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .lineLimit(1)
            }

            Spacer(minLength: 8)

            VStack(alignment: .trailing, spacing: 3) {
                if let window = visit.scheduledWindow {
                    Text(window.components(separatedBy: " ").first ?? window)
                        .font(.subheadline.monospacedDigit())
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
                if visit.status != .notStarted && visit.openFlagsCount > 0 {
                    HStack(spacing: 3) {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .font(.caption2)
                        Text("\(visit.openFlagsCount)")
                            .font(.caption.weight(.semibold))
                    }
                    .foregroundStyle(ReonicTheme.Colors.warning)
                } else if visit.status == .submitted || visit.status == .forcePassed {
                    Image(systemName: "checkmark.circle.fill")
                        .font(.subheadline)
                        .foregroundStyle(ReonicTheme.Colors.success)
                }
            }

            Image(systemName: "chevron.right")
                .font(.caption.weight(.semibold))
                .foregroundStyle(ReonicTheme.Colors.textTertiary)
        }
        .padding(.vertical, 4)
        .contentShape(Rectangle())
    }

    private var subtitle: String {
        let parts = [visit.homeownerName, visit.compactScopeLine].compactMap { $0 }.filter { !$0.isEmpty }
        return parts.joined(separator: " · ")
    }

    private var accentColor: Color {
        if visit.status != .notStarted && visit.openFlagsCount > 0 { return ReonicTheme.Colors.warning }
        if visit.status == .submitted { return ReonicTheme.Colors.success }
        return visit.jobTypes.first.map(ReonicTheme.DomainColors.dot) ?? ReonicTheme.Colors.primaryBlue
    }
}
