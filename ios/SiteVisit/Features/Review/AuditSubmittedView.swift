import SwiftUI
import UIKit

struct AuditSubmittedView: View {
    let visit: VisitSummary?
    let photoCount: Int
    let audioCount: Int
    let signatures: [StepSignatureRecord]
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
                        .font(.system(size: 64))
                        .foregroundStyle(wasForcePassed ? ReonicTheme.Colors.warning : ReonicTheme.Colors.success)

                    Text(wasForcePassed ? "Audit Sent with Field Exception" : "Audit Sent to Office")
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .multilineTextAlignment(.center)
                }
                .padding(.top, 24)

                ReonicAccentCard(accentColor: wasForcePassed ? ReonicTheme.Colors.warning : ReonicTheme.Colors.success) {
                    VStack(alignment: .leading, spacing: 12) {
                        if let visit {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(visit.streetAddress)
                                    .font(ReonicTheme.Typography.headline)
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                Text(visit.fullAddressLine)
                                    .font(ReonicTheme.Typography.subhead)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            }
                            JobTypeTagRow(jobTypes: visit.jobTypes)
                            Divider().overlay(ReonicTheme.Colors.border)
                        }

                        Label("\(photoCount) photos · \(audioCount) voice notes submitted", systemImage: "photo.stack.fill")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)

                        let syncLine = syncSnapshot.pendingCount == 0 && syncSnapshot.isOnline
                            ? "All files synced"
                            : "Saved offline — uploads automatically when signal returns"
                        Label(syncLine, systemImage: syncSnapshot.pendingCount == 0 ? "checkmark.icloud.fill" : "icloud.and.arrow.up")
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)

                        if wasForcePassed {
                            Divider().overlay(ReonicTheme.Colors.border)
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

                if !signatures.isEmpty {
                    signatureBundleCard
                }
            }
            .padding(18)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbar(.hidden, for: .tabBar)
        .safeAreaInset(edge: .bottom) {
            VStack(spacing: 0) {
                Divider().overlay(ReonicTheme.Colors.border)
                ReonicPrimaryButton(
                    title: "Back to Home",
                    systemImage: "house.fill",
                    minHeight: ReonicTheme.Metrics.primaryCTAHeight,
                    action: onBackToHome
                )
                .padding(.horizontal, 18)
                .padding(.vertical, 12)
            }
            .background(ReonicTheme.Colors.canvas)
        }
    }

    private var signatureBundleCard: some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.accentIndigo) {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Label("Customer Signed Bundle", systemImage: "signature")
                        .font(ReonicTheme.Typography.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Spacer()
                    ReonicChip(
                        title: "\(signatures.count) SIGNED",
                        foreground: ReonicTheme.Colors.success,
                        background: ReonicTheme.Colors.successTint
                    )
                }

                ForEach(signatures) { record in
                    VStack(alignment: .leading, spacing: 8) {
                        HStack {
                            Text(record.stepTitle)
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            Spacer()
                            Text(record.signerName)
                                .font(.caption.weight(.medium))
                                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                        }

                        if let data = try? Data(contentsOf: record.resolvedFileURL),
                           let image = UIImage(data: data) {
                            Image(uiImage: image)
                                .resizable()
                                .scaledToFit()
                                .frame(maxWidth: .infinity, maxHeight: 74)
                                .padding(6)
                                .background(Color.white)
                                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                                .overlay(
                                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                                        .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
                                )
                        }
                    }
                    .padding(10)
                    .background(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .fill(ReonicTheme.Colors.fill)
                    )
                }
            }
        }
    }
}
