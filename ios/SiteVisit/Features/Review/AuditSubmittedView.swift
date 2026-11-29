import SwiftUI

struct AuditSubmittedView: View {
    let visit: VisitSummary?
    let photoCount: Int
    let audioCount: Int
    let syncSnapshot: SyncQueueSnapshot
    let wasForcePassed: Bool
    let reasonLabel: String?
    let note: String?
    var onRefreshSync: (() async -> Void)? = nil
    var onRetryUploads: (() async -> Void)? = nil
    let onBackToHome: () -> Void

    private var leaveState: SafeToLeaveState {
        SafeToLeaveState.from(snapshot: syncSnapshot)
    }

    var body: some View {
        ScrollView {
            VStack(spacing: 20) {
                heroStatusBanner

                ReonicAccentCard(accentColor: accentColor) {
                    VStack(alignment: .leading, spacing: 14) {
                        if let visit {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(visit.streetAddress)
                                    .font(.system(size: 22, weight: .bold))
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    .fixedSize(horizontal: false, vertical: true)
                                Text(visit.fullAddressLine)
                                    .font(.system(size: 18, weight: .medium))
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary.opacity(0.75))
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                            JobTypeTagRow(jobTypes: visit.jobTypes)
                            Divider()
                        }

                        Label(
                            "\(photoCount) photos · \(audioCount) voice notes",
                            systemImage: "photo.stack.fill"
                        )
                        .font(.system(size: 20, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)

                        if case .uploadFailed(_, let reason) = leaveState {
                            if let reason, !reason.isEmpty {
                                Text(reason)
                                    .font(.system(size: 18, weight: .semibold))
                                    .foregroundStyle(ReonicTheme.Colors.danger)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                            if let onRetryUploads {
                                ReonicPrimaryButton(
                                    title: "Retry upload",
                                    systemImage: "arrow.clockwise",
                                    fillColor: ReonicTheme.Colors.danger,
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
                                    .font(.system(size: 14, weight: .bold))
                                    .foregroundStyle(ReonicTheme.Colors.warning)
                                if let reasonLabel {
                                    Text(reasonLabel)
                                        .font(.system(size: 19, weight: .bold))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                        .fixedSize(horizontal: false, vertical: true)
                                }
                                if let note, !note.isEmpty {
                                    Text(note)
                                        .font(.system(size: 17, weight: .medium))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary.opacity(0.8))
                                        .fixedSize(horizontal: false, vertical: true)
                                }
                            }
                        }
                    }
                }
            }
            .padding(16)
        }
        .background(backgroundColor)
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbar(.hidden, for: .tabBar)
        .task {
            guard let onRefreshSync else { return }
            while !Task.isCancelled {
                await onRefreshSync()
                if leaveState.isSafeToLeave { break }
                try? await Task.sleep(for: .seconds(1.5))
            }
        }
        .safeAreaInset(edge: .bottom) {
            VStack(spacing: 0) {
                Divider()
                ReonicPrimaryButton(
                    title: "Back to Today",
                    systemImage: "house.fill",
                    fillColor: leaveState.isSafeToLeave ? ReonicTheme.Colors.success : ReonicTheme.Colors.primaryBlue,
                    minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                    action: onBackToHome
                )
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            }
            .background(Color.white)
        }
    }

    private var heroStatusBanner: some View {
        VStack(spacing: 16) {
            Image(systemName: leaveState.systemImage)
                .font(.system(size: 76, weight: .bold))
                .foregroundStyle(accentColor)
                .accessibilityHidden(true)

            Text(leaveState.headline)
                .font(.system(size: 28, weight: .bold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .multilineTextAlignment(.center)
                .lineLimit(nil)
                .fixedSize(horizontal: false, vertical: true)

            if case .stillSending = leaveState {
                ProgressView()
                    .scaleEffect(1.3)
                    .padding(.top, 4)
            }
        }
        .padding(.vertical, 28)
        .padding(.horizontal, 18)
        .frame(maxWidth: .infinity)
        .background(Color.white)
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .stroke(accentColor, lineWidth: 2.5)
        )
        .accessibilityElement(children: .combine)
    }

    private var accentColor: Color {
        switch leaveState {
        case .safeToLeave:
            return ReonicTheme.Colors.success
        case .stillSending:
            return ReonicTheme.Colors.warning
        case .uploadFailed:
            return ReonicTheme.Colors.danger
        }
    }

    private var backgroundColor: Color {
        switch leaveState {
        case .safeToLeave:
            return ReonicTheme.Colors.successTint
        case .stillSending:
            return ReonicTheme.Colors.warningTint
        case .uploadFailed:
            return ReonicTheme.Colors.dangerTint
        }
    }
}
