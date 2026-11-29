import SwiftUI
import UIKit

struct ScheduleView: View {
    @Bindable var viewModel: VisitListViewModel
    let onSelectVisit: (VisitSummary) -> Void

    @State private var selectedDayIndex = 1

    private let weekDays: [(label: String, day: String)] = [
        ("Mo", "28"),
        ("Su", "29"),
        ("Mo", "30"),
        ("Tu", "1"),
        ("We", "2"),
        ("Th", "3"),
        ("Fr", "4")
    ]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                headerRow
                weekDayStrip
                Divider().overlay(ReonicTheme.Colors.border)

                if viewModel.visits.isEmpty {
                    ReonicAccentCard {
                        Text("No appointments loaded yet.")
                            .font(ReonicTheme.Typography.subhead)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                } else {
                    timelineSection
                }
            }
            .padding(.horizontal, 18)
            .padding(.top, 14)
            .padding(.bottom, 120)
        }
        .background(ReonicTheme.Colors.canvas)
        .toolbar(.hidden, for: .navigationBar)
        .task {
            if viewModel.visits.isEmpty {
                await viewModel.loadVisits()
            }
        }
    }

    private var headerRow: some View {
        HStack {
            HStack(spacing: 6) {
                Image(systemName: "line.3.horizontal")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Text("Day")
                    .font(ReonicTheme.Typography.headline)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                Image(systemName: "chevron.down")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
            Spacer()
            Text("Nov. 2026")
                .font(ReonicTheme.Typography.section)
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
            Spacer()
            Color.clear.frame(width: 56, height: 1)
        }
    }

    private var weekDayStrip: some View {
        HStack(spacing: 0) {
            ForEach(Array(weekDays.enumerated()), id: \.offset) { index, item in
                let isSelected = selectedDayIndex == index
                Button {
                    UISelectionFeedbackGenerator().selectionChanged()
                    selectedDayIndex = index
                } label: {
                    VStack(spacing: 6) {
                        Text(item.label)
                            .font(.caption.weight(.medium))
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        Text(item.day)
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(isSelected ? .white : ReonicTheme.Colors.textPrimary)
                            .frame(width: 36, height: 36)
                            .background(
                                Circle()
                                    .fill(isSelected ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.fill)
                            )
                    }
                    .frame(maxWidth: .infinity)
                }
                .buttonStyle(.plain)
            }
        }
    }

    private var timelineSection: some View {
        VStack(alignment: .leading, spacing: 14) {
            ForEach(Array(viewModel.visits.enumerated()), id: \.element.id) { index, visit in
                VStack(alignment: .leading, spacing: 10) {
                    if index == 0 {
                        nowIndicatorLine
                    }

                    HStack(alignment: .top, spacing: 12) {
                        Text(startHourLabel(for: visit, index: index))
                            .font(.caption.weight(.medium))
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .frame(width: 42, alignment: .trailing)
                            .padding(.top, 4)

                        Button {
                            onSelectVisit(visit)
                        } label: {
                            HStack(spacing: 10) {
                                RoundedRectangle(cornerRadius: 3, style: .continuous)
                                    .fill(visit.isCurrentVisit ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.navy.opacity(0.65))
                                    .frame(width: 3.5)

                                VStack(alignment: .leading, spacing: 5) {
                                    HStack(spacing: 6) {
                                        if visit.isCurrentVisit {
                                            ReonicChip(title: "NOW", foreground: ReonicTheme.Colors.accentIndigo, background: ReonicTheme.Colors.card)
                                        }
                                        Text(visit.scheduledWindow ?? "Scheduled")
                                            .font(.caption.weight(.medium))
                                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                        Spacer()
                                        StatusBadge.forVisitStatus(visit.status)
                                    }

                                    Text(visit.streetAddress)
                                        .font(ReonicTheme.Typography.headline)
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)

                                    Text("\(visit.homeownerName ?? visit.fullAddressLine) · \(visit.jobTypes.map(\.displayName).joined(separator: " + "))")
                                        .font(.caption)
                                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                        .lineLimit(2)
                                }
                            }
                            .fixedSize(horizontal: false, vertical: true)
                            .padding(12)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(
                                RoundedRectangle(cornerRadius: 12, style: .continuous)
                                    .fill(visit.isCurrentVisit ? ReonicTheme.Colors.eventFill : ReonicTheme.Colors.fill)
                            )
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
        }
    }

    private var nowIndicatorLine: some View {
        HStack(spacing: 0) {
            Text("10:15")
                .font(.caption2.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.nowRed)
                .frame(width: 42, alignment: .trailing)
                .padding(.trailing, 8)
            Circle()
                .fill(ReonicTheme.Colors.nowRed)
                .frame(width: 8, height: 8)
            Rectangle()
                .fill(ReonicTheme.Colors.nowRed)
                .frame(height: 1.5)
        }
    }

    private func startHourLabel(for visit: VisitSummary, index: Int) -> String {
        if let window = visit.scheduledWindow, let first = window.split(separator: "–").first {
            return first.trimmingCharacters(in: .whitespaces)
        }
        return "\(9 + index * 3):00"
    }
}
