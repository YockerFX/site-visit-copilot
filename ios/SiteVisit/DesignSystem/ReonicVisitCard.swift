import SwiftUI

extension VisitStatus {
    /// Short, calm wording for the single status line on cards.
    var quietLabel: String {
        switch self {
        case .notStarted: return "Not started"
        case .inProgress: return "In progress"
        case .needsFollowUp: return "Action needed"
        case .submitted: return "Sent to office"
        case .forcePassed: return "Sent with open items"
        }
    }
}

extension VisitSummary {
    /// "09:30-11:00 · Familie Weber", skipping whichever part is missing.
    var timeAndHomeownerLine: String {
        var parts: [String] = []
        if let window = scheduledWindow, !window.isEmpty { parts.append(window) }
        if let name = homeownerName, !name.isEmpty { parts.append(name) }
        return parts.joined(separator: " \u{00B7} ")
    }

    /// "Solar PV · Battery · Heat Pump"
    var scopeLine: String {
        jobTypes.map(\.displayName).joined(separator: " \u{00B7} ")
    }

    /// "In progress · 2 watch-outs"
    var statusLine: String {
        guard openFlagsCount > 0 else { return status.quietLabel }
        let noun = openFlagsCount == 1 ? "watch-out" : "watch-outs"
        return "\(status.quietLabel) \u{00B7} \(openFlagsCount) \(noun)"
    }
}

/// One card language for Home and Schedule: address, time and customer, scope, one status line.
/// The whole card is the tap target; no chips.
struct ReonicVisitCard: View {
    let visit: VisitSummary

    var body: some View {
        ReonicCard(padding: ReonicTheme.Spacing.lg) {
            HStack(alignment: .center, spacing: 12) {
                VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
                    Text(visit.streetAddress)
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)

                    if !visit.timeAndHomeownerLine.isEmpty {
                        Text(visit.timeAndHomeownerLine)
                            .font(ReonicTheme.Typography.body)
                            .foregroundStyle(ReonicTheme.Colors.textBody)
                            .fixedSize(horizontal: false, vertical: true)
                    }

                    if !visit.scopeLine.isEmpty {
                        Text(visit.scopeLine)
                            .font(ReonicTheme.Typography.caption)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }

                    Text(visit.statusLine)
                        .font(ReonicTheme.Typography.label)
                        .foregroundStyle(statusColor)
                        .fixedSize(horizontal: false, vertical: true)
                }

                Spacer(minLength: 8)

                Image(systemName: "chevron.right")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.chevron)
                    .accessibilityHidden(true)
            }
        }
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isButton)
    }

    private var statusColor: Color {
        switch visit.status {
        case .needsFollowUp: return ReonicTheme.Colors.warning
        case .submitted, .forcePassed: return ReonicTheme.Colors.success
        case .notStarted, .inProgress: return ReonicTheme.Colors.textSecondary
        }
    }
}
