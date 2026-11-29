import SwiftUI
import UIKit

struct HomeView: View {
    @Bindable var viewModel: VisitListViewModel
    let syncSnapshot: SyncQueueSnapshot
    let onSelectVisit: (VisitSummary) -> Void
    var onQuickVoice: (() -> Void)? = nil
    var onOpenSchedule: (() -> Void)? = nil

    @State private var searchText = ""
    @State private var selectedFilter: VisitFilter = .all
    @State private var completedTaskIds: Set<String> = []
    @State private var isShowingQuickMenu = false

    private enum VisitFilter: String, CaseIterable, Identifiable {
        case all = "All Visits"
        case active = "In Progress"
        case upcoming = "Upcoming"
        var id: String { rawValue }
    }

    private var filteredVisits: [VisitSummary] {
        let base: [VisitSummary]
        switch selectedFilter {
        case .all:
            base = viewModel.visits
        case .active:
            base = viewModel.visits.filter { $0.isCurrentVisit || $0.status == .inProgress || $0.status == .needsFollowUp }
        case .upcoming:
            base = viewModel.visits.filter { $0.status == .notStarted }
        }
        let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return base }
        return base.filter {
            $0.streetAddress.localizedCaseInsensitiveContains(query)
                || $0.city.localizedCaseInsensitiveContains(query)
                || ($0.homeownerName?.localizedCaseInsensitiveContains(query) ?? false)
                || $0.jobDescription.localizedCaseInsensitiveContains(query)
        }
    }

    var body: some View {
        ZStack(alignment: .bottomTrailing) {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    headerSection
                    searchBarRow
                    filterPillRow

                    if viewModel.isLoading && viewModel.visits.isEmpty {
                        loadingSection
                    } else if let error = viewModel.errorMessage, viewModel.visits.isEmpty {
                        errorSection(message: error)
                    } else if filteredVisits.isEmpty {
                        emptySection
                    } else {
                        if let error = viewModel.errorMessage {
                            inlineErrorBanner(message: error)
                        }
                        visitBentoGridSection
                        tasksSection
                        todayOverviewSection
                    }
                }
                .padding(.horizontal, 18)
                .padding(.top, 14)
                .padding(.bottom, 120)
            }
            .background(ReonicTheme.Colors.canvas)
            .toolbar(.hidden, for: .navigationBar)
            .refreshable {
                await viewModel.refresh()
            }
            .task {
                await viewModel.loadVisits()
            }

            if isShowingQuickMenu {
                Color.black.opacity(0.18)
                    .ignoresSafeArea()
                    .onTapGesture {
                        withAnimation(.spring(response: 0.25, dampingFraction: 0.85)) {
                            isShowingQuickMenu = false
                        }
                    }

                quickMenuPopover
                    .padding(.trailing, 18)
                    .padding(.bottom, 152)
                    .transition(.scale(scale: 0.9, anchor: .bottomTrailing).combined(with: .opacity))
            }

            ReonicFAB(
                systemImage: isShowingQuickMenu ? "xmark" : "plus",
                accessibilityLabelText: "Quick actions"
            ) {
                UIImpactFeedbackGenerator(style: .light).impactOccurred()
                withAnimation(.spring(response: 0.28, dampingFraction: 0.82)) {
                    isShowingQuickMenu.toggle()
                }
            }
            .padding(.trailing, 18)
            .padding(.bottom, 86)
        }
    }

    // MARK: - Header (Dribbble + Reonic)

    private var headerSection: some View {
        HStack(alignment: .top, spacing: 12) {
            VStack(alignment: .leading, spacing: 4) {
                Text("Good morning,")
                    .font(ReonicTheme.Typography.body)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                Text("Uwe")
                    .font(ReonicTheme.Typography.largeTitle)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                HStack(spacing: 8) {
                    Text("\(viewModel.visits.count) Visits Today")
                        .font(.footnote.weight(.medium))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    SyncStatusPill(snapshot: syncSnapshot)
                }
                .padding(.top, 2)
            }

            Spacer(minLength: 8)

            // Squircle avatar matching Dribbble reference + Reonic Solar Yellow brand surface
            ZStack {
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .fill(ReonicTheme.Colors.solarYellow)
                    .frame(width: 50, height: 50)
                VStack(spacing: 2) {
                    Image(systemName: "person.fill")
                        .font(.title3.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.navy)
                }
            }
            .overlay(
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
            )
            .accessibilityLabel("Installer Uwe")
        }
    }

    // MARK: - Soft Tinted Search Bar (Dribbble style + Reonic Indigo tint)

    private var searchBarRow: some View {
        HStack(spacing: 12) {
            HStack(spacing: 10) {
                Image(systemName: "magnifyingglass")
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                TextField("Search visits or addresses…", text: $searchText)
                    .font(ReonicTheme.Typography.subhead)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                if !searchText.isEmpty {
                    Button {
                        searchText = ""
                    } label: {
                        Image(systemName: "xmark.circle.fill")
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(.horizontal, 14)
            .frame(height: 46)
            .background(
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .fill(ReonicTheme.Colors.accentIndigoTint.opacity(0.65))
            )

            Button {
                onOpenSchedule?()
            } label: {
                Image(systemName: "line.3.horizontal.decrease")
                    .font(.headline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                    .frame(width: 46, height: 46)
                    .background(
                        RoundedRectangle(cornerRadius: 14, style: .continuous)
                            .fill(ReonicTheme.Colors.fill)
                    )
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Open schedule")
        }
    }

    // MARK: - Category / Filter Pills (Dribbble folder chip + Reonic Indigo)

    private var filterPillRow: some View {
        HStack(spacing: 8) {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(VisitFilter.allCases) { filter in
                        let isSelected = selectedFilter == filter
                        Button {
                            UISelectionFeedbackGenerator().selectionChanged()
                            withAnimation(.easeInOut(duration: 0.18)) {
                                selectedFilter = filter
                            }
                        } label: {
                            HStack(spacing: 6) {
                                Image(systemName: filter == .all ? "folder.fill" : (filter == .active ? "bolt.fill" : "clock"))
                                    .font(.caption.weight(.semibold))
                                Text(filter.rawValue)
                                    .font(.caption.weight(.semibold))
                            }
                            .foregroundStyle(isSelected ? .white : ReonicTheme.Colors.accentIndigo)
                            .padding(.horizontal, 13)
                            .padding(.vertical, 8)
                            .background(
                                RoundedRectangle(cornerRadius: 10, style: .continuous)
                                    .fill(isSelected ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.accentIndigoTint)
                            )
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
        }
    }

    // MARK: - 2-Column Bento Visit Grid + Active Hero Card

    private var visitBentoGridSection: some View {
        let columns = [
            GridItem(.flexible(), spacing: 12),
            GridItem(.flexible(), spacing: 12)
        ]

        return VStack(alignment: .leading, spacing: 12) {
            ReonicSectionHeader(title: "Agenda") {
                onOpenSchedule?()
            }

            if let current = filteredVisits.first(where: \.isCurrentVisit) {
                Button {
                    onSelectVisit(current)
                } label: {
                    ActiveVisitHeroCard(visit: current)
                }
                .buttonStyle(.plain)
            }

            let gridVisits = filteredVisits.filter { !$0.isCurrentVisit }
            if !gridVisits.isEmpty {
                LazyVGrid(columns: columns, spacing: 12) {
                    ForEach(Array(gridVisits.enumerated()), id: \.element.id) { index, visit in
                        Button {
                            onSelectVisit(visit)
                        } label: {
                            VisitBentoTile(visit: visit, isHighlighted: index == 0)
                        }
                        .buttonStyle(.plain)
                    }
                }
            } else if filteredVisits.count == 1, let only = filteredVisits.first, !only.isCurrentVisit {
                Button {
                    onSelectVisit(only)
                } label: {
                    ActiveVisitHeroCard(visit: only)
                }
                .buttonStyle(.plain)
            }
        }
    }

    // MARK: - Tasks Section (Reonic "Aufgaben" style)

    private var tasksSection: some View {
        let tasks: [(id: String, title: String, meta: String)] = [
            ("task-photos", "Upload meter cabinet & roof photos", "Due today · Familie Weber"),
            ("task-asbestos", "Verify corrugated garage roof edge", "Flagged · Lindenweg 7"),
            ("task-signoff", "Collect customer bundle signature", "Before leaving site")
        ]

        return VStack(alignment: .leading, spacing: 10) {
            ReonicSectionHeader(title: "Tasks", showArrow: false)

            VStack(spacing: 0) {
                ForEach(Array(tasks.enumerated()), id: \.element.id) { index, item in
                    let isDone = completedTaskIds.contains(item.id)
                    Button {
                        if isDone {
                            completedTaskIds.remove(item.id)
                        } else {
                            completedTaskIds.insert(item.id)
                            UINotificationFeedbackGenerator().notificationOccurred(.success)
                        }
                    } label: {
                        HStack(alignment: .top, spacing: 12) {
                            ReonicCheckbox(isChecked: isDone)
                                .padding(.top, 2)
                            VStack(alignment: .leading, spacing: 3) {
                                Text(item.title)
                                    .font(ReonicTheme.Typography.headline)
                                    .strikethrough(isDone, color: ReonicTheme.Colors.textSecondary)
                                    .foregroundStyle(isDone ? ReonicTheme.Colors.textSecondary : ReonicTheme.Colors.textPrimary)
                                    .multilineTextAlignment(.leading)
                                Text(item.meta)
                                    .font(.caption.weight(.medium))
                                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                            }
                            Spacer()
                        }
                        .padding(.vertical, 12)
                        .padding(.horizontal, 14)
                    }
                    .buttonStyle(.plain)

                    if index < tasks.count - 1 {
                        Divider()
                            .overlay(ReonicTheme.Colors.border)
                            .padding(.leading, 48)
                    }
                }
            }
            .background(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .fill(ReonicTheme.Colors.card)
            )
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
            )
        }
    }

    // MARK: - Today's Activity Overview (Reonic "Zeiterfassung" dot list)

    private var todayOverviewSection: some View {
        let completedCount = viewModel.visits.filter { $0.status == .submitted || $0.status == .forcePassed }.count
        let openFlags = viewModel.visits.reduce(0) { $0 + $1.openFlagsCount }

        return VStack(alignment: .leading, spacing: 10) {
            ReonicSectionHeader(title: "Today's Summary", showArrow: false)

            VStack(spacing: 0) {
                summaryDotRow(
                    dotColor: ReonicTheme.Colors.success,
                    title: "Site Audits Completed",
                    subtitle: "Ready for office planning",
                    value: "\(completedCount) / \(viewModel.visits.count)"
                )
                Divider().overlay(ReonicTheme.Colors.border).padding(.leading, 34)
                summaryDotRow(
                    dotColor: ReonicTheme.Colors.heatloadOrange,
                    title: "Open Site Watch-Outs",
                    subtitle: "Verify during walkthrough",
                    value: "\(openFlags)"
                )
                Divider().overlay(ReonicTheme.Colors.border).padding(.leading, 34)
                summaryDotRow(
                    dotColor: ReonicTheme.Colors.navy,
                    title: "Field Time Today",
                    subtitle: "09:30 – 16:30 scheduled",
                    value: "4h 0m"
                )
            }
            .background(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .fill(ReonicTheme.Colors.card)
            )
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
            )
        }
    }

    private func summaryDotRow(dotColor: Color, title: String, subtitle: String, value: String) -> some View {
        HStack(spacing: 12) {
            Circle()
                .fill(dotColor)
                .frame(width: 9, height: 9)
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Text(subtitle)
                    .font(.caption)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
            Spacer()
            Text(value)
                .font(.subheadline.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .contentTransition(.numericText())
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 12)
    }

    // MARK: - Quick Menu Popover (Reonic 7.jpg)

    private var quickMenuPopover: some View {
        VStack(alignment: .leading, spacing: 4) {
            if let current = viewModel.visits.first(where: \.isCurrentVisit) ?? viewModel.visits.first {
                quickMenuRow(icon: "camera.viewfinder", title: "Open \(current.streetAddress)") {
                    isShowingQuickMenu = false
                    onSelectVisit(current)
                }
            }
            quickMenuRow(icon: "waveform.circle", title: "Voice Assistant") {
                isShowingQuickMenu = false
                onQuickVoice?()
            }
            quickMenuRow(icon: "calendar", title: "Today's Schedule") {
                isShowingQuickMenu = false
                onOpenSchedule?()
            }
        }
        .padding(10)
        .frame(width: 240)
        .background(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.menuCornerRadius, style: .continuous)
                .fill(ReonicTheme.Colors.card)
        )
        .overlay(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.menuCornerRadius, style: .continuous)
                .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
        )
        .shadow(color: .black.opacity(0.10), radius: 20, y: 8)
    }

    private func quickMenuRow(icon: String, title: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 12) {
                Image(systemName: icon)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                    .frame(width: 34, height: 34)
                    .background(
                        RoundedRectangle(cornerRadius: 10, style: .continuous)
                            .fill(ReonicTheme.Colors.accentIndigoTint)
                    )
                Text(title)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Spacer()
            }
            .padding(.horizontal, 8)
            .padding(.vertical, 6)
        }
        .buttonStyle(.plain)
    }

    // MARK: - Loading / Error / Empty

    private var loadingSection: some View {
        ReonicAccentCard {
            HStack(spacing: 12) {
                ProgressView()
                Text("Loading today's visits…")
                    .font(ReonicTheme.Typography.subhead)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
            .frame(maxWidth: .infinity, minHeight: 72, alignment: .leading)
        }
    }

    private func errorSection(message: String) -> some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.danger) {
            VStack(alignment: .leading, spacing: 12) {
                Label("Could not load visits", systemImage: "exclamationmark.triangle.fill")
                    .font(ReonicTheme.Typography.headline)
                    .foregroundStyle(ReonicTheme.Colors.danger)
                Text(message)
                    .font(ReonicTheme.Typography.subhead)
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
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
            }
        }
    }

    private var emptySection: some View {
        ReonicAccentCard {
            VStack(spacing: 12) {
                Image(systemName: "house")
                    .font(.largeTitle)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                Text("No Visits Found")
                    .font(ReonicTheme.Typography.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Text("Pull down to refresh or adjust your search filter.")
                    .font(ReonicTheme.Typography.subhead)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .multilineTextAlignment(.center)
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 20)
        }
    }
}

/// Active current visit card combining Reonic Agenda bar + Dribbble bold card hierarchy.
private struct ActiveVisitHeroCard: View {
    let visit: VisitSummary

    var body: some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.accentIndigo) {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    if visit.isCurrentVisit {
                        ReonicChip(title: "NOW")
                    }
                    if let window = visit.scheduledWindow {
                        Text(window)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                    Spacer()
                    StatusBadge.forVisitStatus(visit.status)
                }

                Text(visit.streetAddress)
                    .font(.system(size: 20, weight: .bold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                Text(subtitleLine)
                    .font(ReonicTheme.Typography.subhead)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)

                JobTypeTagRow(jobTypes: visit.jobTypes)

                if visit.openFlagsCount > 0 {
                    HStack(spacing: 6) {
                        StatusBadge(
                            title: "\(visit.openFlagsCount) Watch-Outs",
                            systemImage: "flag.fill",
                            foreground: ReonicTheme.Colors.warning,
                            background: ReonicTheme.Colors.warningTint
                        )
                        Spacer()
                        Label("Start Walkthrough", systemImage: "arrow.right")
                            .font(.caption.weight(.bold))
                            .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                    }
                    .padding(.top, 2)
                }
            }
        }
    }

    private var subtitleLine: String {
        let homeowner = visit.homeownerName ?? visit.fullAddressLine
        return "\(homeowner) · \(visit.fullAddressLine)"
    }
}

/// Dribbble-inspired rounded bento tile with Reonic Indigo / Tint palette.
private struct VisitBentoTile: View {
    let visit: VisitSummary
    let isHighlighted: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                if let primary = visit.jobTypes.first {
                    Circle()
                        .fill(isHighlighted ? Color.white.opacity(0.9) : ReonicTheme.DomainColors.dot(for: primary))
                        .frame(width: 8, height: 8)
                }
                Text(visit.scheduledWindow ?? "Today")
                    .font(.caption2.weight(.semibold))
                    .foregroundStyle(isHighlighted ? Color.white.opacity(0.85) : ReonicTheme.Colors.accentIndigo)
                    .lineLimit(1)
                Spacer(minLength: 2)
            }

            Text(visit.streetAddress)
                .font(.headline.weight(.bold))
                .foregroundStyle(isHighlighted ? .white : ReonicTheme.Colors.textPrimary)
                .lineLimit(2)
                .multilineTextAlignment(.leading)

            Text(visit.jobDescription)
                .font(.caption)
                .foregroundStyle(isHighlighted ? Color.white.opacity(0.86) : ReonicTheme.Colors.textSecondary)
                .lineLimit(3)
                .multilineTextAlignment(.leading)

            Spacer(minLength: 4)

            HStack {
                Text(visit.homeownerName ?? visit.city)
                    .font(.caption2.weight(.semibold))
                    .foregroundStyle(isHighlighted ? Color.white.opacity(0.9) : ReonicTheme.Colors.textSecondary)
                    .lineLimit(1)
                Spacer()
                Image(systemName: "arrow.up.right")
                    .font(.caption2.weight(.bold))
                    .foregroundStyle(isHighlighted ? .white : ReonicTheme.Colors.accentIndigo)
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, minHeight: 162, alignment: .topLeading)
        .background(
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .fill(isHighlighted ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.eventFill.opacity(0.75))
        )
        .overlay(
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .strokeBorder(isHighlighted ? Color.clear : ReonicTheme.Colors.border, lineWidth: 1)
        )
    }
}
