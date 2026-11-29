import SwiftUI

struct ReonicPrimaryButton: View {
    let title: String
    var systemImage: String?
    var fillColor: Color = ReonicTheme.Colors.ink
    var minHeight: CGFloat = ReonicTheme.Metrics.primaryCTAHeight
    var isLoading: Bool = false
    var isDisabled: Bool = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                if isLoading {
                    ProgressView()
                        .tint(ReonicTheme.Colors.onInk)
                } else if let systemImage {
                    Image(systemName: systemImage)
                        .font(.title3.weight(.semibold))
                        .accessibilityHidden(true)
                }
                Text(title)
                    .font(ReonicTheme.Typography.button)
                    .multilineTextAlignment(.center)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .foregroundStyle(isDisabled || isLoading ? ReonicTheme.Colors.textSecondary : ReonicTheme.Colors.onInk)
            .frame(maxWidth: .infinity, minHeight: minHeight)
            .padding(.horizontal, 20)
            .padding(.vertical, 8)
            .background(
                Capsule()
                    .fill(isDisabled || isLoading ? ReonicTheme.Colors.border : fillColor)
            )
            .contentShape(Capsule())
        }
        .buttonStyle(.reonicPressable)
        .disabled(isDisabled || isLoading)
    }
}

struct ReonicSecondaryButton: View {
    let title: String
    var systemImage: String?
    var foregroundColor: Color = ReonicTheme.Colors.textBody
    /// Kept for source compatibility. Secondary pills are filled, not outlined.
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
                        .accessibilityHidden(true)
                }
                Text(title)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .multilineTextAlignment(.center)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .foregroundStyle(isDisabled ? ReonicTheme.Colors.textSecondary : foregroundColor)
            .frame(maxWidth: .infinity, minHeight: minHeight)
            .padding(.horizontal, 20)
            .padding(.vertical, 8)
            .background(Capsule().fill(ReonicTheme.Colors.secondarySurface))
            .contentShape(Capsule())
        }
        .buttonStyle(.reonicPressable)
        .disabled(isDisabled)
    }
}

/// Text-only action for low-emphasis choices ("Can't do this now", "Finish visit").
struct ReonicTertiaryButton: View {
    let title: String
    var systemImage: String?
    var minHeight: CGFloat = 56
    var accessibilityLabelText: String?
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 8) {
                if let systemImage {
                    Image(systemName: systemImage)
                        .font(.body.weight(.semibold))
                        .accessibilityHidden(true)
                }
                Text(title)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .foregroundStyle(ReonicTheme.Colors.textBody)
            .frame(maxWidth: .infinity, minHeight: minHeight)
            .contentShape(Rectangle())
        }
        .buttonStyle(.reonicPressable)
        .accessibilityLabel(accessibilityLabelText ?? title)
    }
}

/// White surface, 1 pt zinc border, 10 pt radius, no shadow.
struct ReonicCard<Content: View>: View {
    var backgroundColor: Color = ReonicTheme.Colors.card
    var padding: CGFloat = ReonicTheme.Metrics.cardPadding
    @ViewBuilder let content: () -> Content

    var body: some View {
        content()
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(backgroundColor)
            .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .stroke(ReonicTheme.Colors.border, lineWidth: ReonicTheme.Metrics.borderWidth)
            )
    }
}

/// Source-compatible wrapper. The coloured accent stripe is intentionally not drawn any more.
struct ReonicAccentCard<Content: View>: View {
    var accentColor: Color?
    var backgroundColor: Color = ReonicTheme.Colors.card
    var padding: CGFloat = ReonicTheme.Metrics.cardPadding
    @ViewBuilder let content: () -> Content

    var body: some View {
        ReonicCard(backgroundColor: backgroundColor, padding: padding, content: content)
    }
}

struct JobTypeTagRow: View {
    let jobTypes: [JobType]

    var body: some View {
        FlowWrapLayout(spacing: 8) {
            ForEach(jobTypes) { type in
                HStack(spacing: 5) {
                    Image(systemName: type.systemImage)
                        .font(.subheadline.weight(.semibold))
                        .accessibilityHidden(true)
                    Text(type.displayName)
                        .font(.subheadline.weight(.semibold))
                }
                .foregroundStyle(ReonicTheme.Colors.textBody)
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
                .background(Capsule().fill(ReonicTheme.Colors.secondarySurface))
            }
        }
    }
}

/// Small neutral chip: coloured icon plus a word. The fill is always neutral.
struct StatusBadge: View {
    let title: String
    let systemImage: String
    let foreground: Color
    var background: Color = ReonicTheme.Colors.secondarySurface

    var body: some View {
        HStack(spacing: 5) {
            Image(systemName: systemImage)
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(foreground)
                .accessibilityHidden(true)
            Text(title)
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(ReonicTheme.Colors.textBody)
                .lineLimit(nil)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 5)
        .background(Capsule().fill(ReonicTheme.Colors.secondarySurface))
        .accessibilityElement(children: .combine)
    }

    static func forVisitStatus(_ status: VisitStatus) -> StatusBadge {
        let color: Color
        switch status {
        case .notStarted: color = ReonicTheme.Colors.textSecondary
        case .inProgress: color = ReonicTheme.Colors.ink
        case .needsFollowUp, .forcePassed: color = ReonicTheme.Colors.warning
        case .submitted: color = ReonicTheme.Colors.success
        }
        return StatusBadge(title: status.label, systemImage: status.systemImage, foreground: color)
    }

    static func forSlotStatus(_ status: SlotStatus) -> StatusBadge {
        let color: Color
        switch status {
        case .pending, .skipped: color = ReonicTheme.Colors.textSecondary
        case .captured, .verified: color = ReonicTheme.Colors.success
        case .retakeNeeded: color = ReonicTheme.Colors.danger
        }
        return StatusBadge(title: status.label, systemImage: status.systemImage, foreground: color)
    }

    static func forSeverity(_ severity: FlagSeverity) -> StatusBadge {
        let color: Color
        switch severity {
        case .info: color = ReonicTheme.Colors.textSecondary
        case .warning: color = ReonicTheme.Colors.warning
        case .critical: color = ReonicTheme.Colors.danger
        }
        return StatusBadge(title: severity.label, systemImage: severity.systemImage, foreground: color)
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
            return (title, "arrow.triangle.2.circlepath", ReonicTheme.Colors.ink, ReonicTheme.Colors.secondarySurface)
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
                        .fill(isRecording ? ReonicTheme.Colors.ink : ReonicTheme.Colors.border)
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

/// Opaque bottom bar for `safeAreaInset(edge: .bottom)`: canvas background that also fills the home-indicator
/// area, with a 1 pt top divider, so scrolling content never shows through or runs underneath the buttons.
struct ReonicBottomBar<Content: View>: View {
    @ViewBuilder let content: () -> Content

    var body: some View {
        VStack(spacing: 0) {
            Rectangle()
                .fill(ReonicTheme.Colors.border)
                .frame(height: ReonicTheme.Metrics.borderWidth)
                .accessibilityHidden(true)
            content()
                .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
                .padding(.top, ReonicTheme.Spacing.sm)
                .padding(.bottom, ReonicTheme.Spacing.xs)
        }
        .frame(maxWidth: .infinity)
        .background(ReonicTheme.Colors.canvas.ignoresSafeArea(edges: .bottom))
    }
}
