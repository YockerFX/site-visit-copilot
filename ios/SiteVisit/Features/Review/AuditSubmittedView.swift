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

                    Text(wasForcePassed ? "Audit Sent with Field Exception" : "Audit Sent to Office")
                        .accessibilityIdentifier("submitted.title")
                        .font(.title2.weight(.bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .multilineTextAlignment(.center)
                }
                .padding(.top, 24)

                ReonicAccentCard(accentColor: wasForcePassed ? ReonicTheme.Colors.warning : ReonicTheme.Colors.success) {
                    VStack(alignment: .leading, spacing: 12) {
                        if let visit {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(visit.streetAddress)
                                    .font(.headline)
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                Text(visit.fullAddressLine)
                                    .font(.subheadline)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            }
                            JobTypeTagRow(jobTypes: visit.jobTypes)
                            Divider()
                        }

                        Label("\(photoCount) photos and \(audioCount) voice notes submitted", systemImage: "photo.stack.fill")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)

                        let syncLine = syncSnapshot.pendingCount == 0 && syncSnapshot.isOnline
                            ? "All files synced"
                            : "Saved offline — uploads automatically when signal returns"
                        Label(syncLine, systemImage: syncSnapshot.pendingCount == 0 ? "checkmark.icloud.fill" : "icloud.and.arrow.up")
                            .accessibilityIdentifier("submitted.sync")
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)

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
                                }
                                if let note, !note.isEmpty {
                                    Text(note)
                                        .font(.footnote)
                                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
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
                .accessibilityIdentifier("submitted.backHome")
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            }
            .background(ReonicTheme.Colors.card)
        }
    }
}
