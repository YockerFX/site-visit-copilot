import SwiftUI

struct AuditSubmittedView: View {
    let visit: VisitSummary?
    let photoCount: Int
    let audioCount: Int
    let syncSnapshot: SyncQueueSnapshot
    let wasForcePassed: Bool
    let reasonLabel: String?
    let note: String?
    let onReturnHome: () -> Void

    var body: some View {
        List {
            Section {
                VStack(spacing: 12) {
                    Image(systemName: wasForcePassed ? "checkmark.shield.fill" : "checkmark.circle.fill")
                        .font(.system(size: 54))
                        .foregroundStyle(wasForcePassed ? ReonicTheme.Colors.warning : ReonicTheme.Colors.success)

                    Text(wasForcePassed ? "Submitted with Exception" : "Visit Submitted")
                        .font(.title2.weight(.bold))
                        .accessibilityIdentifier("submitted.title")

                    Text(visit?.streetAddress ?? "Site Visit")
                        .font(.subheadline)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
                .frame(maxWidth: .infinity)
                .padding(.vertical, 20)
            }

            Section("Summary") {
                LabeledContent("Photos Uploaded", value: "\(photoCount)")
                LabeledContent("Audio Recordings", value: "\(audioCount)")
                LabeledContent("Sync Status") {
                    Text(syncSnapshot.isOnline && syncSnapshot.pendingCount == 0 ? "Synced" : "Queued (\(syncSnapshot.pendingCount))")
                        .foregroundStyle(
                            syncSnapshot.isOnline && syncSnapshot.pendingCount == 0
                                ? ReonicTheme.Colors.success
                                : ReonicTheme.Colors.warning
                        )
                }
                if wasForcePassed, let reasonLabel {
                    LabeledContent("Exception Reason", value: reasonLabel)
                }
                if let note, !note.isEmpty {
                    Text(note)
                        .font(.subheadline)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
            }
        }
        .listStyle(.insetGrouped)
        .navigationBarBackButtonHidden(true)
        .safeAreaInset(edge: .bottom) {
            ReonicPrimaryButton(title: "Back to Today", systemImage: "house.fill", action: onReturnHome)
                .accessibilityIdentifier("submitted.backHome")
                .padding(.horizontal, 16)
                .padding(.vertical, 10)
                .background(.bar)
        }
    }
}
