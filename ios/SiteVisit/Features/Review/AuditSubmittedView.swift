import SwiftUI

struct AuditSubmittedView: View {
    let visit: VisitSummary?
    let photoCount: Int
    let audioCount: Int
    let syncSnapshot: SyncQueueSnapshot
    let wasForcePassed: Bool
    let reasonLabel: String?
    let note: String?
    var openItemCount: Int = 0
    var onRefreshSync: (() async -> Void)? = nil
    var onRetryUploads: (() async -> Void)? = nil
    var onNothingCaptured: (() -> Void)? = nil
    let onBackToHome: () -> Void

    private var variant: SafeToLeaveVariant {
        SafeToLeaveResolver.variant(
            snapshot: syncSnapshot,
            capturedPhotoCount: photoCount,
            capturedNoteCount: audioCount,
            openItemCount: openItemCount,
            leftAnyway: wasForcePassed
        )
    }

    var body: some View {
        ScrollView {
            VStack(spacing: ReonicTheme.Spacing.md) {
                statusIcon
                    .padding(.top, 72)

                Text(titleText)
                    .reonicHeadline()
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityAddTraits(.isHeader)

                Text(summaryText)
                    .font(ReonicTheme.Typography.body)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)

                if case .uploadFailed = variant, let onRetryUploads {
                    ReonicSecondaryButton(title: "Retry upload", systemImage: "arrow.clockwise") {
                        Task { await onRetryUploads() }
                    }
                    .padding(.top, 8)
                }
            }
            .frame(maxWidth: .infinity)
            .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
            .padding(.bottom, ReonicTheme.Spacing.xxl)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbar(.hidden, for: .tabBar)
        .task {
            if variant == .nothingCaptured {
                onNothingCaptured?()
                return
            }
            guard let onRefreshSync else { return }
            while !Task.isCancelled {
                await onRefreshSync()
                if SafeToLeaveState.from(snapshot: syncSnapshot).isSafeToLeave { break }
                try? await Task.sleep(for: .seconds(1.5))
            }
        }
        .safeAreaInset(edge: .bottom) {
            VStack(spacing: 0) {
                Divider()
                ReonicPrimaryButton(
                    title: variant == .nothingCaptured ? "Back to steps" : "Back to today",
                    minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                    action: variant == .nothingCaptured ? (onNothingCaptured ?? onBackToHome) : onBackToHome
                )
                .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
                .padding(.vertical, ReonicTheme.Spacing.sm)
            }
            .background(ReonicTheme.Colors.canvas)
        }
    }

    @ViewBuilder
    private var statusIcon: some View {
        if case .stillSending = variant {
            ProgressView()
                .scaleEffect(1.8)
                .frame(width: 72, height: 72)
                .accessibilityHidden(true)
        } else {
            Image(systemName: variant.showsSuccess || isSentVariant ? "checkmark.circle.fill" : variant.systemImage)
                .font(.system(size: 72, weight: .regular))
                .foregroundStyle(iconColor)
                .accessibilityHidden(true)
        }
    }

    private var isSentVariant: Bool {
        if case .sentWithOpenItems = variant { return true }
        return false
    }

    private var iconColor: Color {
        switch variant {
        case .safeToLeave: return ReonicTheme.Colors.success
        case .sentWithOpenItems: return ReonicTheme.Colors.ink
        case .uploadFailed: return ReonicTheme.Colors.danger
        case .openItemsRemain: return ReonicTheme.Colors.warning
        case .stillSending, .nothingCaptured: return ReonicTheme.Colors.textSecondary
        }
    }

    private var titleText: String {
        switch variant {
        case .safeToLeave, .sentWithOpenItems: return "Visit sent to office"
        case .stillSending: return "Sending visit"
        case .uploadFailed: return "Upload incomplete"
        case .openItemsRemain: return "Items still open"
        case .nothingCaptured: return "Nothing captured yet"
        }
    }

    /// One line only. Failure details and counts of what is still open come from the variant.
    private var summaryText: String {
        let photoNoun = photoCount == 1 ? "photo" : "photos"
        let noteNoun = audioCount == 1 ? "voice note" : "voice notes"
        let counts = "\(photoCount) \(photoNoun) \u{00B7} \(audioCount) \(noteNoun)"
        switch variant {
        case .safeToLeave:
            return counts
        case .sentWithOpenItems(let count):
            return "\(count) open \(count == 1 ? "item" : "items") noted for the planner"
        case .stillSending, .openItemsRemain:
            return variant.headline
        case .uploadFailed(_, let reason):
            if let reason, !reason.isEmpty { return reason }
            return variant.headline
        case .nothingCaptured:
            return "Take a photo or leave a voice note first."
        }
    }
}
