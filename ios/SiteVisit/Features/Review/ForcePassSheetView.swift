import SwiftUI

struct ForcePassSheetView: View {
    @Bindable var viewModel: AuditReviewViewModel
    let onConfirm: () -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    summaryBox

                    VStack(alignment: .leading, spacing: 10) {
                        Text("SELECT EXCEPTION REASON")
                            .font(.caption.weight(.bold))
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)

                        ForEach(ForcePassReason.allCases) { reason in
                            let isSelected = viewModel.selectedForcePassReason == reason
                            Button {
                                viewModel.selectedForcePassReason = reason
                            } label: {
                                HStack(spacing: 12) {
                                    Image(systemName: isSelected ? "checkmark.circle.fill" : "circle")
                                        .font(.title3)
                                        .foregroundStyle(isSelected ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.textSecondary)
                                    Text(reason.label)
                                        .font(.subheadline.weight(.semibold))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                        .multilineTextAlignment(.leading)
                                    Spacer()
                                }
                                .padding(.horizontal, 14)
                                .frame(maxWidth: .infinity, minHeight: 54, alignment: .leading)
                                .background(
                                    RoundedRectangle(cornerRadius: 12, style: .continuous)
                                        .fill(isSelected ? ReonicTheme.DomainColors.electricalTint : ReonicTheme.Colors.card)
                                )
                                .overlay(
                                    RoundedRectangle(cornerRadius: 12, style: .continuous)
                                        .stroke(isSelected ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.border, lineWidth: 1.5)
                                )
                            }
                            .buttonStyle(.plain)
                            .accessibilityIdentifier("forcePass.reason.\(reason.rawValue)")
                            .accessibilityAddTraits(isSelected ? .isSelected : [])
                        }
                    }

                    VStack(alignment: .leading, spacing: 6) {
                        Text(viewModel.selectedForcePassReason == .other
                             ? "NOTE FOR OFFICE PLANNER (REQUIRED)"
                             : "NOTE FOR OFFICE PLANNER (OPTIONAL)")
                            .font(.caption.weight(.bold))
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)

                        TextField(
                            "Add a short note for the office planner (optional)",
                            text: $viewModel.forcePassNote,
                            axis: .vertical
                        )
                        .lineLimit(3...5)
                        .accessibilityIdentifier("forcePass.note")
                        .padding(12)
                        .background(ReonicTheme.Colors.card)
                        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                        .overlay(
                            RoundedRectangle(cornerRadius: 12, style: .continuous)
                                .stroke(ReonicTheme.Colors.border, lineWidth: 1)
                        )
                    }

                    Toggle(isOn: $viewModel.forcePassConfirmed) {
                        Text("I confirm that all accessible site evidence is captured and ready for the office.")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    }
                    .tint(ReonicTheme.Colors.primaryBlue)
                    .accessibilityIdentifier("forcePass.confirmToggle")
                    .padding(14)
                    .background(ReonicTheme.Colors.card)
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .overlay(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .stroke(ReonicTheme.Colors.border, lineWidth: 1)
                    )
                }
                .padding(16)
            }
            .background(ReonicTheme.Colors.canvas)
            .navigationTitle("Force Pass Audit")
            .navigationBarTitleDisplayMode(.inline)
            .safeAreaInset(edge: .bottom) {
                VStack(spacing: 10) {
                    Divider()
                    VStack(spacing: 10) {
                        ReonicPrimaryButton(
                            title: "Confirm Force Pass & Submit",
                            systemImage: "checkmark.shield.fill",
                            fillColor: ReonicTheme.Colors.warning,
                            isDisabled: !viewModel.canConfirmForcePass,
                            action: onConfirm
                        )
                        .accessibilityIdentifier("forcePass.confirm")
                        ReonicSecondaryButton(title: "Go Back to Checks") {
                            dismiss()
                        }
                        .accessibilityIdentifier("forcePass.back")
                    }
                    .padding(.horizontal, 16)
                    .padding(.bottom, 12)
                }
                .background(ReonicTheme.Colors.card)
            }
        }
    }

    private var summaryBox: some View {
        let openIssues = viewModel.result?.unresolvedIssues ?? []
        let summaryText: String
        if openIssues.isEmpty {
            summaryText = "Submitting with offline / manual field exception."
        } else {
            let titles = openIssues.map(\.title).joined(separator: ", ")
            summaryText = "Overriding \(openIssues.count) open checks: \(titles)"
        }

        return ReonicAccentCard(accentColor: ReonicTheme.Colors.warning, backgroundColor: ReonicTheme.Colors.warningTint) {
            VStack(alignment: .leading, spacing: 6) {
                Label("Field Exception Override", systemImage: "exclamationmark.shield.fill")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Text(summaryText)
                    .font(.subheadline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
            }
        }
    }
}
