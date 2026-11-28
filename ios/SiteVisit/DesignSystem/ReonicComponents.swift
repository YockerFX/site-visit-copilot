import SwiftUI

struct ReonicPrimaryButton: View {
    let title: String
    var systemImage: String?
    var fillColor: Color = ReonicTheme.Colors.primaryBlue
    var minHeight: CGFloat = ReonicTheme.Metrics.primaryCTAHeight
    var isLoading: Bool = false
    var isDisabled: Bool = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                if isLoading {
                    ProgressView()
                        .tint(.white)
                } else if let systemImage {
                    Image(systemName: systemImage)
                        .font(.title3.weight(.bold))
                }
                Text(title)
                    .font(.system(.title3, design: .default, weight: .bold))
                    .multilineTextAlignment(.center)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .foregroundStyle(.white)
            .frame(maxWidth: .infinity, minHeight: minHeight)
            .padding(.horizontal, 16)
            .padding(.vertical, 8)
            .background(
                RoundedRectangle(cornerRadius: 16, style: .continuous)
                    .fill(isDisabled || isLoading ? ReonicTheme.Colors.textSecondary.opacity(0.45) : fillColor)
            )
        }
        .buttonStyle(.plain)
        .disabled(isDisabled || isLoading)
    }
}

struct ReonicSecondaryButton: View {
    let title: String
    var systemImage: String?
    var foregroundColor: Color = ReonicTheme.Colors.textPrimary
    var borderColor: Color = ReonicTheme.Colors.border
    var minHeight: CGFloat = ReonicTheme.Metrics.minButtonHeight
    var isDisabled: Bool = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                if let systemImage {
                    Image(systemName: systemImage)
                        .font(.body.weight(.semibold))
                }
                Text(title)
                    .font(.system(.headline, design: .default, weight: .semibold))
                    .multilineTextAlignment(.center)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .foregroundStyle(isDisabled ? ReonicTheme.Colors.textSecondary : foregroundColor)
            .frame(maxWidth: .infinity, minHeight: minHeight)
            .padding(.horizontal, 16)
            .padding(.vertical, 8)
            .background(
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .fill(ReonicTheme.Colors.card)
            )
            .overlay(
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .stroke(borderColor, lineWidth: 1.5)
            )
        }
        .buttonStyle(.plain)
        .disabled(isDisabled)
    }
}

struct ReonicAccentCard<Content: View>: View {
    var accentColor: Color?
    var backgroundColor: Color = ReonicTheme.Colors.card
    var padding: CGFloat = ReonicTheme.Metrics.cardPadding
    @ViewBuilder let content: () -> Content

    var body: some View {
        HStack(spacing: 0) {
            if let accentColor {
                Rectangle()
                    .fill(accentColor)
                    .frame(width: ReonicTheme.Metrics.accentStripeWidth)
            }
            content()
                .padding(padding)
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .background(backgroundColor)
        .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                .stroke(ReonicTheme.Colors.border, lineWidth: 1)
        )
    }
}

struct DomainAccentBar: View {
    var body: some View {
        HStack(spacing: 4) {
            Capsule().fill(ReonicTheme.DomainColors.solarTint)
            Capsule().fill(ReonicTheme.DomainColors.batteryTint)
            Capsule().fill(ReonicTheme.DomainColors.electricalTint)
            Capsule().fill(ReonicTheme.DomainColors.heatPumpTint)
        }
        .frame(height: 6)
        .accessibilityHidden(true)
    }
}

struct JobTypeTagRow: View {
    let jobTypes: [JobType]

    var body: some View {
        FlowWrapLayout(spacing: 8) {
            ForEach(jobTypes) { type in
                HStack(spacing: 5) {
                    Image(systemName: type.systemImage)
                        .font(.caption.weight(.bold))
                    Text(type.displayName)
                        .font(.caption.weight(.semibold))
                }
                .foregroundStyle(ReonicTheme.DomainColors.foreground(for: type))
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
                .background(
                    Capsule()
                        .fill(ReonicTheme.DomainColors.tint(for: type))
                )
            }
        }
    }
}

struct StatusBadge: View {
    let title: String
    let systemImage: String
    let foreground: Color
    let background: Color

    var body: some View {
        HStack(spacing: 5) {
            Image(systemName: systemImage)
                .font(.caption.weight(.bold))
                .accessibilityHidden(true)
            Text(title)
                .font(.caption.weight(.semibold))
                .lineLimit(nil)
                .fixedSize(horizontal: false, vertical: true)
        }
        .foregroundStyle(foreground)
        .padding(.horizontal, 10)
        .padding(.vertical, 5)
        .background(Capsule().fill(background))
        .accessibilityElement(children: .combine)
    }

    static func forVisitStatus(_ status: VisitStatus) -> StatusBadge {
        switch status {
        case .notStarted:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.textSecondary,
                background: ReonicTheme.Colors.neutralTint
            )
        case .inProgress:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.primaryBlue,
                background: ReonicTheme.DomainColors.electricalTint
            )
        case .needsFollowUp:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.warning,
                background: ReonicTheme.Colors.warningTint
            )
        case .submitted:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.success,
                background: ReonicTheme.Colors.successTint
            )
        case .forcePassed:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.warning,
                background: ReonicTheme.Colors.warningTint
            )
        }
    }

    static func forSlotStatus(_ status: SlotStatus) -> StatusBadge {
        switch status {
        case .pending:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.textSecondary,
                background: ReonicTheme.Colors.neutralTint
            )
        case .captured, .verified:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.success,
                background: ReonicTheme.Colors.successTint
            )
        case .skipped:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.textSecondary,
                background: ReonicTheme.Colors.neutralTint
            )
        case .retakeNeeded:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.danger,
                background: ReonicTheme.Colors.dangerTint
            )
        }
    }

    static func forSeverity(_ severity: FlagSeverity) -> StatusBadge {
        switch severity {
        case .info:
            return StatusBadge(
                title: severity.label,
                systemImage: severity.systemImage,
                foreground: ReonicTheme.Colors.primaryBlue,
                background: ReonicTheme.DomainColors.electricalTint
            )
        case .warning:
            return StatusBadge(
                title: severity.label,
                systemImage: severity.systemImage,
                foreground: ReonicTheme.Colors.warning,
                background: ReonicTheme.Colors.warningTint
            )
        case .critical:
            return StatusBadge(
                title: severity.label,
                systemImage: severity.systemImage,
                foreground: ReonicTheme.Colors.danger,
                background: ReonicTheme.Colors.dangerTint
            )
        }
    }
}

struct SyncStatusPill: View {
    let snapshot: SyncQueueSnapshot

    var body: some View {
        let (title, icon, fg, bg) = displayTuple
        return StatusBadge(title: title, systemImage: icon, foreground: fg, background: bg)
    }

    private var displayTuple: (String, String, Color, Color) {
        let title = SyncStatusFormatter.statusText(for: snapshot)
        if snapshot.syncingCount > 0 {
            return (title, "arrow.triangle.2.circlepath", ReonicTheme.Colors.primaryBlue, ReonicTheme.DomainColors.electricalTint)
        }
        if snapshot.failedCount > 0 {
            return (title, "exclamationmark.icloud", ReonicTheme.Colors.danger, ReonicTheme.Colors.dangerTint)
        }
        if !snapshot.isOnline {
            return (title, "wifi.slash", ReonicTheme.Colors.warning, ReonicTheme.Colors.warningTint)
        }
        if snapshot.pendingCount > 0 {
            return (title, "icloud.and.arrow.up", ReonicTheme.Colors.warning, ReonicTheme.Colors.warningTint)
        }
        if snapshot.uploadedCount > 0 || snapshot.lastSyncedAt != nil {
            return (title, "checkmark.icloud.fill", ReonicTheme.Colors.success, ReonicTheme.Colors.successTint)
        }
        return (title, "icloud.and.arrow.up", ReonicTheme.Colors.textSecondary, ReonicTheme.Colors.neutralTint)
    }
}

struct WaveformCard: View {
    let isRecording: Bool
    let elapsedSeconds: TimeInterval
    let meterLevel: Float
    let title: String

    private let barMultipliers: [CGFloat] = [0.35, 0.7, 0.5, 0.95, 0.65, 1.0, 0.55, 0.85, 0.45, 0.75, 0.4, 0.6]

    var body: some View {
        HStack(spacing: 12) {
            Circle()
                .fill(isRecording ? ReonicTheme.Colors.danger : ReonicTheme.Colors.textSecondary.opacity(0.4))
                .frame(width: 12, height: 12)

            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Text(formattedDuration(elapsedSeconds))
                    .font(.system(.caption, design: .monospaced).weight(.semibold))
                    .foregroundStyle(isRecording ? ReonicTheme.Colors.danger : ReonicTheme.Colors.textSecondary)
            }

            Spacer(minLength: 8)

            HStack(spacing: 3) {
                ForEach(Array(barMultipliers.enumerated()), id: \.offset) { _, multiplier in
                    let activeLevel = isRecording ? max(0.2, CGFloat(meterLevel) * multiplier) : 0.18
                    Capsule()
                        .fill(isRecording ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.border)
                        .frame(width: 4, height: max(6, activeLevel * 28))
                }
            }
            .frame(height: 30)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 12)
        .background(ReonicTheme.Colors.card)
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .stroke(isRecording ? ReonicTheme.Colors.danger.opacity(0.6) : ReonicTheme.Colors.border, lineWidth: 1.5)
        )
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(title), \(formattedDuration(elapsedSeconds))")
    }

    private func formattedDuration(_ duration: TimeInterval) -> String {
        let total = max(0, Int(duration.rounded(.down)))
        let minutes = total / 60
        let seconds = total % 60
        return String(format: "%02d:%02d", minutes, seconds)
    }
}

struct FlowWrapLayout: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let maxWidth = proposal.width ?? .infinity
        var currentX: CGFloat = 0
        var currentY: CGFloat = 0
        var lineHeight: CGFloat = 0
        var totalWidth: CGFloat = 0

        for subview in subviews {
            let size = subview.sizeThatFits(.unspecified)
            if currentX + size.width > maxWidth, currentX > 0 {
                currentX = 0
                currentY += lineHeight + spacing
                lineHeight = 0
            }
            currentX += size.width + spacing
            lineHeight = max(lineHeight, size.height)
            totalWidth = max(totalWidth, currentX)
        }

        return CGSize(width: min(totalWidth, maxWidth), height: currentY + lineHeight)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var currentX = bounds.minX
        var currentY = bounds.minY
        var lineHeight: CGFloat = 0

        for subview in subviews {
            let size = subview.sizeThatFits(.unspecified)
            if currentX + size.width > bounds.maxX, currentX > bounds.minX {
                currentX = bounds.minX
                currentY += lineHeight + spacing
                lineHeight = 0
            }
            subview.place(at: CGPoint(x: currentX, y: currentY), proposal: ProposedViewSize(size))
            currentX += size.width + spacing
            lineHeight = max(lineHeight, size.height)
        }
    }
}
