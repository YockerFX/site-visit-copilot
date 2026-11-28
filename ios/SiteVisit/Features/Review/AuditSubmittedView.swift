import SwiftUI

struct AuditSubmittedView: View {
    let visit: VisitSummary?
    let photoCount: Int
    let audioCount: Int
    let syncSnapshot: SyncQueueSnapshot
    let wasForcePassed: Bool
    let reasonLabel: String?
    let note: String?
    let onBackToHome: () -> Void

    var body: some View {
        ScrollView {
            VStack(spacing: 20) {
                VStack(spacing: 12) {
                    Image(systemName: wasForcePassed ? "checkmark.shield.fill" : "checkmark.circle.fill")
                        .font(.system(size: 68))
                        .foregroundStyle(wasForcePassed ? ReonicTheme.Colors.warning : ReonicTheme.Colors.success)
                        .accessibilityHidden(true)

                    Text(wasForcePassed ? "Audit Sent with Field Exception" : "Audit Sent to Office")
                        .font(.title2.weight(.bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .multilineTextAlignment(.center)
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(.top, 24)

                ReonicAccentCard(accentColor: wasForcePassed ? ReonicTheme.Colors.warning : ReonicTheme.Colors.success) {
                    VStack(alignment: .leading, spacing: 12) {
                        if let visit {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(visit.streetAddress)
                                    .font(.headline)
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    .lineLimit(nil)
                                Text(visit.fullAddressLine)
                                    .font(.subheadline)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                    .lineLimit(nil)
                            }
                            JobTypeTagRow(jobTypes: visit.jobTypes)
                            Divider()
                        }

                        Label("\(photoCount) photos and \(audioCount) voice notes captured", systemImage: "photo.stack.fill")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .lineLimit(nil)
                            .fixedSize(horizontal: false, vertical: true)

                        let syncLine = SyncStatusFormatter.statusText(for: syncSnapshot)
                        let syncIcon: String = {
                            if syncSnapshot.syncingCount > 0 { return "arrow.triangle.2.circlepath" }
                            if syncSnapshot.failedCount > 0 { return "exclamationmark.icloud" }
                            if syncSnapshot.pendingCount > 0 { return "icloud.and.arrow.up" }
                            if syncSnapshot.uploadedCount > 0 || syncSnapshot.lastSyncedAt != nil { return "checkmark.icloud.fill" }
                            return "icloud.and.arrow.up"
                        }()
                        Label(syncLine, systemImage: syncIcon)
                            .font(.subheadline)
                            .foregroundStyle(syncSnapshot.failedCount > 0 ? ReonicTheme.Colors.danger : ReonicTheme.Colors.textSecondary)
                            .lineLimit(nil)
                            .fixedSize(horizontal: false, vertical: true)
                            .accessibilityElement(children: .combine)

                        if wasForcePassed {
                            Divider()
                            VStack(alignment: .leading, spacing: 4) {
                                Text("FIELD EXCEPTION RECORD")
                                    .font(.caption.weight(.bold))
                                    .foregroundStyle(ReonicTheme.Colors.warning)
                                if let reasonLabel {
                                    Text(reasonLabel)
                                        .font(.subheadline.weight(.semibold))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                        .lineLimit(nil)
                                }
                                if let note, !note.isEmpty {
                                    Text(note)
                                        .font(.footnote)
                                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                        .lineLimit(nil)
                                }
                            }
                        }
                    }
                }
            }
            .padding(16)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbar(.hidden, for: .tabBar)
        .safeAreaInset(edge: .bottom) {
            VStack(spacing: 0) {
                Divider()
                ReonicPrimaryButton(
                    title: "Back to Home",
                    systemImage: "house.fill",
                    minHeight: ReonicTheme.Metrics.primaryCTAHeight,
                    action: onBackToHome
                )
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            }
            .background(ReonicTheme.Colors.card)
        }
    }
}
