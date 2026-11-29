import SwiftUI

// MARK: - Pressed feedback

/// Subtle pressed state for every tappable row, card and pill. Opacity always; the small scale
/// is skipped when Reduce Motion is on. Layout bounds never change.
struct ReonicPressableStyle: ButtonStyle {
    func makeBody(configuration: ButtonStyleConfiguration) -> some View {
        ReonicPressableBody(configuration: configuration)
    }
}

private struct ReonicPressableBody: View {
    let configuration: ButtonStyleConfiguration
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        configuration.label
            .opacity(configuration.isPressed ? 0.7 : 1)
            .scaleEffect(configuration.isPressed && !reduceMotion ? 0.985 : 1)
            .animation(reduceMotion ? nil : .easeOut(duration: 0.12), value: configuration.isPressed)
    }
}

extension ButtonStyle where Self == ReonicPressableStyle {
    static var reonicPressable: ReonicPressableStyle { ReonicPressableStyle() }
}

// MARK: - Screen header

/// The one header used on every screen: left-aligned semibold title in the content, an optional
/// supporting line, and an optional trailing control (for example the voice toggle).
struct ReonicScreenHeader<Trailing: View>: View {
    let title: String
    var subtitle: String?
    @ViewBuilder let trailing: () -> Trailing

    var body: some View {
        HStack(alignment: .top, spacing: ReonicTheme.Spacing.sm) {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xxs) {
                Text(title)
                    .reonicHeadline()
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityAddTraits(.isHeader)
                if let subtitle, !subtitle.isEmpty {
                    Text(subtitle)
                        .font(ReonicTheme.Typography.body)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            Spacer(minLength: ReonicTheme.Spacing.xs)
            trailing()
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

extension ReonicScreenHeader where Trailing == EmptyView {
    init(title: String, subtitle: String? = nil) {
        self.init(title: title, subtitle: subtitle) { EmptyView() }
    }
}

// MARK: - Empty state

/// One icon and one calm line. No card, no call to action.
struct ReonicEmptyState: View {
    let systemImage: String
    let title: String

    var body: some View {
        VStack(spacing: ReonicTheme.Spacing.sm) {
            Image(systemName: systemImage)
                .font(.largeTitle)
                .foregroundStyle(ReonicTheme.Colors.chevron)
                .accessibilityHidden(true)
            Text(title)
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, ReonicTheme.Spacing.xxl + ReonicTheme.Spacing.xl)
        .accessibilityElement(children: .combine)
    }
}

// MARK: - Icon plus text row

/// Status row used by watch-outs and the review list. The icon shares the title's font and sits on the
/// first text baseline, so it stays aligned with the first line at every Dynamic Type size.
struct ReonicFlagRow<Accessory: View>: View {
    private let systemImage: String
    private let tint: Color
    private let title: String
    private let detail: String?
    private let extraDetail: String?
    private let showsChevron: Bool
    private let accessory: Accessory

    @ScaledMetric(relativeTo: .body) private var iconColumn: CGFloat = 26

    init(
        systemImage: String,
        tint: Color,
        title: String,
        detail: String? = nil,
        extraDetail: String? = nil,
        showsChevron: Bool = false,
        @ViewBuilder accessory: () -> Accessory
    ) {
        self.systemImage = systemImage
        self.tint = tint
        self.title = title
        self.detail = detail
        self.extraDetail = extraDetail
        self.showsChevron = showsChevron
        self.accessory = accessory()
    }

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: ReonicTheme.Spacing.sm) {
            Image(systemName: systemImage)
                .font(.body.weight(.semibold))
                .foregroundStyle(tint)
                .frame(width: iconColumn, alignment: .leading)
                .accessibilityHidden(true)

            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xxs) {
                Text(title)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)
                if let detail, !detail.isEmpty {
                    Text(detail)
                        .font(ReonicTheme.Typography.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .multilineTextAlignment(.leading)
                        .fixedSize(horizontal: false, vertical: true)
                }
                if let extraDetail, !extraDetail.isEmpty {
                    Text(extraDetail)
                        .font(ReonicTheme.Typography.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                accessory
            }

            Spacer(minLength: ReonicTheme.Spacing.xs)

            if showsChevron {
                Image(systemName: "chevron.right")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.chevron)
                    .accessibilityHidden(true)
            }
        }
    }
}

extension ReonicFlagRow where Accessory == EmptyView {
    init(
        systemImage: String,
        tint: Color,
        title: String,
        detail: String? = nil,
        extraDetail: String? = nil,
        showsChevron: Bool = false
    ) {
        self.init(
            systemImage: systemImage,
            tint: tint,
            title: title,
            detail: detail,
            extraDetail: extraDetail,
            showsChevron: showsChevron
        ) { EmptyView() }
    }
}

// MARK: - Segmented progress

/// Thin segmented bar: done = ink, current = mid grey, upcoming = border. Falls back to a single
/// linear bar for long checklists. Purely visual; the owner supplies the spoken progress.
struct ReonicSegmentedProgress: View {
    let completed: Int
    let total: Int

    private let maxSegments = 12

    var body: some View {
        Group {
            if total > 0 && total <= maxSegments {
                HStack(spacing: 4) {
                    ForEach(0..<total, id: \.self) { index in
                        Capsule()
                            .fill(color(for: index))
                            .frame(height: 6)
                    }
                }
            } else {
                ProgressView(value: Double(min(max(completed, 0), max(total, 1))), total: Double(max(total, 1)))
                    .tint(ReonicTheme.Colors.ink)
            }
        }
        .accessibilityHidden(true)
    }

    private func color(for index: Int) -> Color {
        if index < completed { return ReonicTheme.Colors.ink }
        if index == completed { return ReonicTheme.Colors.ring }
        return ReonicTheme.Colors.border
    }
}

// MARK: - Sentence case for display

extension String {
    /// "Meter Cabinet (Open)" -> "Meter cabinet (open)". Words that are acronyms (HAK, PV) or contain
    /// digits keep their form. Display only; stored and server data is never rewritten.
    var reonicSentenceCased: String {
        let words = components(separatedBy: " ")
        var result: [String] = []
        var seenLetterWord = false
        for word in words {
            let letters = word.filter { $0.isLetter }
            if letters.isEmpty || word.contains(where: { $0.isNumber }) {
                if !letters.isEmpty {
                    seenLetterWord = true
                }
                result.append(word)
                continue
            }
            let isAcronym = letters.count >= 2 && letters == letters.uppercased()
            var out = isAcronym ? word : word.lowercased()
            if !seenLetterWord, !isAcronym, let first = out.firstIndex(where: { $0.isLetter }) {
                out.replaceSubrange(first...first, with: String(out[first]).uppercased())
            }
            seenLetterWord = true
            result.append(out)
        }
        return result.joined(separator: " ")
    }
}

extension ChecklistSlot {
    var displayTitle: String { title.reonicSentenceCased }
}

extension ChecklistZone {
    var displayTitle: String { title.reonicSentenceCased }
}
