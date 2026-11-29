import SwiftUI

struct ScheduleView: View {
    @Bindable var viewModel: VisitListViewModel
    let onSelectVisit: (VisitSummary) -> Void

    @State private var selectedDate: Date = Calendar.current.startOfDay(for: Date())
    @State private var weekOffset: Int = 0

    private let calendar: Calendar = {
        var cal = Calendar.current
        cal.firstWeekday = 2 // Monday start for European field teams
        return cal
    }()

    private var today: Date {
        calendar.startOfDay(for: Date())
    }

    private var visibleWeekDays: [Date] {
        daysForWeek(offset: weekOffset)
    }

    private var monthHeaderTitle: String {
        let formatter = DateFormatter()
        formatter.dateFormat = "MMMM yyyy"
        return formatter.string(from: selectedDate)
    }

    private var selectedDayTitle: String {
        if calendar.isDateInToday(selectedDate) {
            return "Today"
        }
        if calendar.isDateInTomorrow(selectedDate) {
            return "Tomorrow"
        }
        if calendar.isDateInYesterday(selectedDate) {
            return "Yesterday"
        }
        let formatter = DateFormatter()
        formatter.dateFormat = "EEEE, MMM d"
        return formatter.string(from: selectedDate)
    }

    private var visitsForSelectedDay: [VisitSummary] {
        viewModel.visits
            .filter { calendar.isDate($0.scheduledDayDate, inSameDayAs: selectedDate) }
            .sorted { ($0.scheduledWindow ?? "99:99") < ($1.scheduledWindow ?? "99:99") }
    }

    var body: some View {
        VStack(spacing: 0) {
            weeklyCalendarHeader

            Divider()

            List {
                if let errorMessage = viewModel.errorMessage {
                    Section {
                        HStack(spacing: 10) {
                            Image(systemName: "wifi.exclamationmark")
                                .foregroundStyle(ReonicTheme.Colors.warning)
                            Text(errorMessage)
                                .font(.footnote)
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            Spacer()
                            Button("Retry") {
                                Task { await viewModel.refresh() }
                            }
                            .buttonStyle(.bordered)
                        }
                    }
                }

                if viewModel.isLoading && viewModel.visits.isEmpty {
                    Section {
                        HStack {
                            Spacer()
                            ProgressView("Loading schedule...")
                                .padding(.vertical, 32)
                            Spacer()
                        }
                    }
                    .listRowBackground(Color.clear)
                } else if visitsForSelectedDay.isEmpty {
                    Section {
                        ContentUnavailableView(
                            "No Visits Scheduled",
                            systemImage: "calendar.badge.checkmark",
                            description: Text("Select another day above to view planned site visits.")
                        )
                        .padding(.vertical, 28)
                    }
                    .listRowBackground(Color.clear)
                } else {
                    Section(selectedDayTitle) {
                        ForEach(visitsForSelectedDay) { visit in
                            Button {
                                onSelectVisit(visit)
                            } label: {
                                ScheduleAgendaRow(visit: visit)
                            }
                            .buttonStyle(.plain)
                            .accessibilityIdentifier("schedule.visit.\(visit.id)")
                        }
                    }
                }
            }
            .listStyle(.insetGrouped)
            .refreshable {
                await viewModel.refresh()
            }
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationTitle("Schedule")
        .navigationBarTitleDisplayMode(.large)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                if !calendar.isDateInToday(selectedDate) || weekOffset != 0 {
                    Button("Today") {
                        withAnimation(.snappy(duration: 0.25)) {
                            weekOffset = 0
                            selectedDate = today
                        }
                    }
                    .font(.subheadline.weight(.semibold))
                }
            }
        }
        .task {
            if viewModel.visits.isEmpty {
                await viewModel.loadVisits()
            }
        }
    }

    // MARK: - Scrollable Weekly Calendar Strip

    private var weeklyCalendarHeader: some View {
        VStack(spacing: 10) {
            HStack {
                Text(monthHeaderTitle)
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                Spacer()

                HStack(spacing: 16) {
                    Button {
                        shiftWeek(by: -1)
                    } label: {
                        Image(systemName: "chevron.left")
                            .font(.subheadline.weight(.semibold))
                            .frame(width: 32, height: 32)
                    }
                    .accessibilityLabel("Previous week")

                    Button {
                        shiftWeek(by: 1)
                    } label: {
                        Image(systemName: "chevron.right")
                            .font(.subheadline.weight(.semibold))
                            .frame(width: 32, height: 32)
                    }
                    .accessibilityLabel("Next week")
                }
                .foregroundStyle(ReonicTheme.Colors.primaryBlue)
            }
            .padding(.horizontal, 16)

            // Horizontally swipeable 5-week pager (-2 to +2 weeks around current week)
            TabView(selection: $weekOffset) {
                ForEach(-2...2, id: \.self) { offset in
                    weekRow(days: daysForWeek(offset: offset))
                        .tag(offset)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            .frame(height: 68)
            .onChange(of: weekOffset) { _, newOffset in
                let newDays = daysForWeek(offset: newOffset)
                if !newDays.contains(where: { calendar.isDate($0, inSameDayAs: selectedDate) }) {
                    // Keep the same weekday index when swiping between weeks.
                    let weekday = calendar.component(.weekday, from: selectedDate)
                    selectedDate = newDays.first(where: { calendar.component(.weekday, from: $0) == weekday }) ?? newDays[0]
                }
            }
        }
        .padding(.top, 8)
        .padding(.bottom, 10)
        .background(ReonicTheme.Colors.card)
    }

    private func weekRow(days: [Date]) -> some View {
        HStack(spacing: 0) {
            ForEach(days, id: \.self) { day in
                let isSelected = calendar.isDate(day, inSameDayAs: selectedDate)
                let isToday = calendar.isDate(day, inSameDayAs: today)
                let dayVisits = viewModel.visits.filter { calendar.isDate($0.scheduledDayDate, inSameDayAs: day) }
                let hasFlags = dayVisits.contains { $0.status != .notStarted && $0.openFlagsCount > 0 }

                Button {
                    withAnimation(.snappy(duration: 0.2)) {
                        selectedDate = day
                    }
                } label: {
                    VStack(spacing: 5) {
                        Text(shortWeekday(day))
                            .font(.caption2.weight(.medium))
                            .foregroundStyle(isSelected ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.textSecondary)

                        ZStack {
                            if isSelected {
                                Circle()
                                    .fill(ReonicTheme.Colors.primaryBlue)
                                    .frame(width: 34, height: 34)
                            } else if isToday {
                                Circle()
                                    .fill(ReonicTheme.Colors.accentIndigoTint)
                                    .frame(width: 34, height: 34)
                            }

                            Text("\(calendar.component(.day, from: day))")
                                .font(.callout.weight(isSelected || isToday ? .semibold : .regular).monospacedDigit())
                                .foregroundStyle(
                                    isSelected
                                        ? .white
                                        : isToday
                                            ? ReonicTheme.Colors.primaryBlue
                                            : ReonicTheme.Colors.textPrimary
                                )
                        }

                        Circle()
                            .fill(
                                dayVisits.isEmpty
                                    ? .clear
                                    : hasFlags ? ReonicTheme.Colors.warning : ReonicTheme.Colors.primaryBlue.opacity(0.7)
                            )
                            .frame(width: 5, height: 5)
                    }
                    .frame(maxWidth: .infinity)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
        .padding(.horizontal, 12)
    }

    private func shiftWeek(by delta: Int) {
        let clamped = max(-2, min(2, weekOffset + delta))
        withAnimation(.snappy(duration: 0.25)) {
            weekOffset = clamped
        }
    }

    private func daysForWeek(offset: Int) -> [Date] {
        guard let shifted = calendar.date(byAdding: .weekOfYear, value: offset, to: today),
              let interval = calendar.dateInterval(of: .weekOfYear, for: shifted) else {
            return [today]
        }
        return (0..<7).compactMap { dayIndex in
            calendar.date(byAdding: .day, value: dayIndex, to: interval.start)
        }
    }

    private func shortWeekday(_ date: Date) -> String {
        let formatter = DateFormatter()
        formatter.dateFormat = "EEEEE"
        return formatter.string(from: date).uppercased()
    }
}

private struct ScheduleAgendaRow: View {
    let visit: VisitSummary

    private var timeParts: (start: String, end: String?) {
        guard let window = visit.scheduledWindow else { return ("All day", nil) }
        let clean = window.replacingOccurrences(of: "–", with: "-")
        let parts = clean.split(separator: "-").map { $0.trimmingCharacters(in: .whitespaces) }
        if parts.count >= 2 {
            return (parts[0], parts[1])
        }
        return (window, nil)
    }

    var body: some View {
        HStack(alignment: .center, spacing: 12) {
            VStack(alignment: .trailing, spacing: 2) {
                Text(timeParts.start)
                    .font(.subheadline.weight(.semibold).monospacedDigit())
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                if let end = timeParts.end {
                    Text(end)
                        .font(.caption.monospacedDigit())
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
            }
            .frame(width: 48, alignment: .trailing)

            RoundedRectangle(cornerRadius: 2)
                .fill(railColor)
                .frame(width: 3, height: 42)

            VStack(alignment: .leading, spacing: 3) {
                Text(visit.streetAddress)
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(1)

                Text(secondarySubtitle)
                    .font(.subheadline)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .lineLimit(1)
            }

            Spacer(minLength: 8)

            statusAccessory

            Image(systemName: "chevron.right")
                .font(.caption.weight(.semibold))
                .foregroundStyle(ReonicTheme.Colors.textTertiary)
        }
        .padding(.vertical, 4)
        .contentShape(Rectangle())
    }

    @ViewBuilder
    private var statusAccessory: some View {
        if visit.status != .notStarted && visit.openFlagsCount > 0 {
            HStack(spacing: 3) {
                Image(systemName: "exclamationmark.triangle.fill")
                    .font(.caption)
                Text("\(visit.openFlagsCount)")
                    .font(.caption.weight(.semibold))
            }
            .foregroundStyle(ReonicTheme.Colors.warning)
        } else if visit.status == .submitted || visit.status == .forcePassed {
            Image(systemName: "checkmark.circle.fill")
                .foregroundStyle(ReonicTheme.Colors.success)
        }
    }

    private var secondarySubtitle: String {
        [visit.homeownerName, visit.compactScopeLine]
            .compactMap { $0 }
            .filter { !$0.isEmpty }
            .joined(separator: " · ")
    }

    private var railColor: Color {
        if visit.status != .notStarted && visit.openFlagsCount > 0 { return ReonicTheme.Colors.warning }
        if visit.status == .submitted || visit.status == .forcePassed { return ReonicTheme.Colors.success }
        return visit.jobTypes.first.map(ReonicTheme.DomainColors.dot) ?? ReonicTheme.Colors.primaryBlue
    }
}
