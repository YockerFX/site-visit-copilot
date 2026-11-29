import SwiftUI

struct ReonicPrimaryButton: View {
    let title: String
    var systemImage: String?
    var fillColor: Color = ReonicTheme.Colors.accentIndigo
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
                        .font(.body.weight(.semibold))
                }
                Text(title)
                    .font(ReonicTheme.Typography.headline)
                    .multilineTextAlignment(.center)
                    .lineLimit(2)
            }
            .foregroundStyle(.white)
            .frame(maxWidth: .infinity, minHeight: minHeight)
            .padding(.horizontal, 18)
            .background(
                Capsule()
                    .fill(isDisabled || isLoading ? ReonicTheme.Colors.textSecondary.opacity(0.35) : fillColor)
            )
        }
        .buttonStyle(.plain)
        .disabled(isDisabled || isLoading)
    }
}

struct ReonicSecondaryButton: View {
    let title: String
    var systemImage: String?
    var foregroundColor: Color = ReonicTheme.Colors.accentIndigo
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
                    .font(ReonicTheme.Typography.headline)
                    .multilineTextAlignment(.center)
                    .lineLimit(2)
            }
            .foregroundStyle(isDisabled ? ReonicTheme.Colors.textSecondary : foregroundColor)
            .frame(maxWidth: .infinity, minHeight: minHeight)
            .padding(.horizontal, 18)
            .background(
                Capsule()
                    .fill(ReonicTheme.Colors.card)
            )
            .overlay(
                Capsule()
                    .strokeBorder(borderColor, lineWidth: 1)
            )
        }
        .buttonStyle(.plain)
        .disabled(isDisabled)
    }
}

/// Flat list/row card: 1 pt hairline border, no shadow, optional vertical accent stripe
/// on the leading edge. Use for dense lists; use `softCard` for standalone field-screen cards.
struct ReonicAccentCard<Content: View>: View {
    var accentColor: Color?
    var backgroundColor: Color = ReonicTheme.Colors.card
    var padding: CGFloat = ReonicTheme.Metrics.cardPadding
    @ViewBuilder let content: () -> Content

    var body: some View {
        HStack(spacing: 12) {
            if let accentColor {
                Capsule()
                    .fill(accentColor)
                    .frame(width: ReonicTheme.Metrics.accentStripeWidth)
            }
            content()
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .fixedSize(horizontal: false, vertical: true)
        .padding(padding)
        .background(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                .fill(backgroundColor)
        )
        .overlay(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
        )
    }
}

/// Row of category tags, each a neutral pill with a colored category dot.
struct JobTypeTagRow: View {
    let jobTypes: [JobType]

    var body: some View {
        FlowWrapLayout(spacing: 8) {
            ForEach(jobTypes) { type in
                HStack(spacing: 6) {
                    Circle()
                        .fill(ReonicTheme.DomainColors.dot(for: type))
                        .frame(width: 8, height: 8)
                    Text(type.displayName)
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 5)
                .background(
                    RoundedRectangle(cornerRadius: ReonicTheme.Metrics.chipCornerRadius, style: .continuous)
                        .fill(ReonicTheme.Colors.fill)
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
                .font(.caption2.weight(.bold))
            Text(title)
                .font(.caption.weight(.semibold))
                .lineLimit(1)
        }
        .foregroundStyle(foreground)
        .padding(.horizontal, 9)
        .padding(.vertical, 4)
        .background(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.chipCornerRadius, style: .continuous)
                .fill(background)
        )
    }

    static func forVisitStatus(_ status: VisitStatus) -> StatusBadge {
        switch status {
        case .notStarted:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.textSecondary,
                background: ReonicTheme.Colors.fill
            )
        case .inProgress:
            return StatusBadge(
                title: status.label,
                systemImage: status.systemImage,
                foreground: ReonicTheme.Colors.accentIndigo,
                background: ReonicTheme.Colors.accentIndigoTint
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
                background: ReonicTheme.Colors.fill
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
                background: ReonicTheme.Colors.fill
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
                foreground: ReonicTheme.Colors.accentIndigo,
                background: ReonicTheme.Colors.accentIndigoTint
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
        if snapshot.syncingCount > 0 {
            return ("Syncing…", "arrow.triangle.2.circlepath", ReonicTheme.Colors.accentIndigo, ReonicTheme.Colors.accentIndigoTint)
        }
        if !snapshot.isOnline {
            let text = snapshot.pendingCount > 0 ? "\(snapshot.pendingCount) Offline" : "Offline"
            return (text, "wifi.slash", ReonicTheme.Colors.warning, ReonicTheme.Colors.warningTint)
        }
        if snapshot.pendingCount > 0 {
            return ("\(snapshot.pendingCount) Pending", "icloud.and.arrow.up", ReonicTheme.Colors.warning, ReonicTheme.Colors.warningTint)
        }
        if snapshot.failedCount > 0 {
            return ("\(snapshot.failedCount) Retry", "exclamationmark.icloud", ReonicTheme.Colors.danger, ReonicTheme.Colors.dangerTint)
        }
        return ("Offline-ready", "checkmark.icloud.fill", ReonicTheme.Colors.success, ReonicTheme.Colors.successTint)
    }
}

/// Live recording card: animated level bars plus a red REC indicator while recording.
struct WaveformCard: View {
    let isRecording: Bool
    let elapsedSeconds: TimeInterval
    let meterLevel: Float
    let title: String

    private let barMultipliers: [CGFloat] = [
        0.35, 0.72, 0.48, 0.95, 0.62, 1.0, 0.54, 0.86, 0.42, 0.78, 0.44, 0.68, 0.52, 0.9, 0.38
    ]

    var body: some View {
        HStack(spacing: 12) {
            ZStack {
                Circle()
                    .fill(isRecording ? ReonicTheme.Colors.nowRed : ReonicTheme.Colors.textPrimary)
                    .frame(width: 34, height: 34)
                Image(systemName: isRecording ? "stop.fill" : "mic.fill")
                    .font(.caption.weight(.bold))
                    .foregroundStyle(.white)
            }

            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(1)
                HStack(spacing: 3) {
                    ForEach(Array(barMultipliers.enumerated()), id: \.offset) { _, multiplier in
                        let activeLevel = isRecording ? max(0.22, CGFloat(meterLevel) * multiplier) : 0.22 * multiplier
                        Capsule()
                            .fill(isRecording ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.checkboxBorder)
                            .frame(width: 3, height: max(5, activeLevel * 24))
                    }
                }
                .frame(height: 24)
            }

            Spacer(minLength: 6)

            Text(formattedDuration(elapsedSeconds))
                .font(.system(.subheadline, design: .monospaced).weight(.semibold))
                .contentTransition(.numericText())
                .foregroundStyle(isRecording ? ReonicTheme.Colors.nowRed : ReonicTheme.Colors.textPrimary)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 12)
        .background(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                .fill(ReonicTheme.Colors.fill)
        )
        .overlay(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                .strokeBorder(isRecording ? ReonicTheme.Colors.nowRed.opacity(0.45) : ReonicTheme.Colors.border, lineWidth: 1)
        )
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

/// Elevated card: soft drop shadow, no border, optional short accent line on top.
/// Use for standalone cards on the simplified field screens; use `ReonicAccentCard` for dense lists.
struct SoftCardModifier: ViewModifier {
    var accent: Color?

    func body(content: Content) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            if let accent {
                Capsule()
                    .fill(accent)
                    .frame(width: 56, height: 5)
                    .padding(.bottom, 14)
            }
            content
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(20)
        .background(
            RoundedRectangle(cornerRadius: 22, style: .continuous)
                .fill(ReonicTheme.Colors.card)
                .shadow(color: ReonicTheme.Colors.navy.opacity(0.08), radius: 16, y: 6)
        )
    }
}

extension View {
    func softCard(accent: Color? = nil) -> some View {
        modifier(SoftCardModifier(accent: accent))
    }
}
