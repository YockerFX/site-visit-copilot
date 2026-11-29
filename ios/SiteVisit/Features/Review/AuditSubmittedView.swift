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
            VStack(alignment: .leading, spacing: 16) {
                statusHeader

                if variant != .nothingCaptured {
                    detailsCard
                }
            }
            .padding(16)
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
                    title: variant == .nothingCaptured ? "Back to steps" : "Back to Today",
                    minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                    action: variant == .nothingCaptured ? (onNothingCaptured ?? onBackToHome) : onBackToHome
                )
                .padding(.horizontal, 16)
                .padding(.vertical, 10)
            }
            .background(ReonicTheme.Colors.canvas)
        }
    }

    private var statusHeader: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 12) {
                if case .stillSending = variant {
                    ProgressView()
                        .padding(.top, 6)
                        .accessibilityHidden(true)
                } else {
                    Image(systemName: variant.systemImage)
                        .font(.title2.weight(.semibold))
                        .foregroundStyle(iconColor)
                        .padding(.top, 4)
                        .accessibilityHidden(true)
                }

                Text(variant.headline)
                    .reonicHeadline()
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(.top, 12)
        .accessibilityElement(children: .combine)
    }

    private var iconColor: Color {
        switch variant {
        case .safeToLeave: return ReonicTheme.Colors.success
        case .uploadFailed: return ReonicTheme.Colors.danger
        case .openItemsRemain: return ReonicTheme.Colors.warning
        case .stillSending, .sentWithOpenItems, .nothingCaptured: return ReonicTheme.Colors.textSecondary
        }
    }

    private var detailsCard: some View {
        ReonicCard {
            VStack(alignment: .leading, spacing: 14) {
                if let visit {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(visit.streetAddress)
                            .font(ReonicTheme.Typography.title)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .fixedSize(horizontal: false, vertical: true)
                        Text(visit.fullAddressLine)
                            .font(ReonicTheme.Typography.body)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    Divider()
                }

                Label(
                    "\(photoCount) photos \u{00B7} \(audioCount) voice notes",
                    systemImage: "photo.on.rectangle"
                )
                .font(ReonicTheme.Typography.bodyStrong)
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)

                if case .uploadFailed(_, let reason) = variant {
                    if let reason, !reason.isEmpty {
                        Text(reason)
                            .font(ReonicTheme.Typography.body)
                            .foregroundStyle(ReonicTheme.Colors.danger)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if let onRetryUploads {
                        ReonicPrimaryButton(
                            title: "Retry upload",
                            systemImage: "arrow.clockwise",
                            minHeight: ReonicTheme.Metrics.fieldButtonHeight
                        ) {
                            Task { await onRetryUploads() }
                        }
                    }
                }

                if wasForcePassed {
                    Divider()
                    VStack(alignment: .leading, spacing: 6) {
                        Text("EXCEPTION RECORDED")
                            .reonicEyebrow()
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        if let reasonLabel {
                            Text(reasonLabel)
                                .font(ReonicTheme.Typography.bodyStrong)
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        if let note, !note.isEmpty {
                            Text(note)
                                .font(ReonicTheme.Typography.body)
                                .foregroundStyle(ReonicTheme.Colors.textBody)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
            }
        }
    }
}
