import SwiftUI

struct ForcePassSheetView: View {
    @Bindable var viewModel: AuditReviewViewModel
    let onConfirm: () -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 24) {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Why are you leaving?")
                            .reonicHeadline()
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .fixedSize(horizontal: false, vertical: true)
                        Text(summaryText)
                            .font(ReonicTheme.Typography.body)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }

                    VStack(spacing: 10) {
                        ForEach(ForcePassReason.selectableReasons) { reason in
                            reasonRow(reason)
                        }
                    }

                    VStack(alignment: .leading, spacing: 8) {
                        Text(viewModel.selectedForcePassReason == .other
                             ? "Note for the planner (required)"
                             : "Note for the planner (optional)")
                            .font(ReonicTheme.Typography.label)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)

                        TextField(
                            "Add a short note",
                            text: $viewModel.forcePassNote,
                            axis: .vertical
                        )
                        .lineLimit(2...4)
                        .font(ReonicTheme.Typography.body)
                        .padding(14)
                        .background(ReonicTheme.Colors.card)
                        .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
                        .overlay(
                            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                                .stroke(ReonicTheme.Colors.border, lineWidth: ReonicTheme.Metrics.borderWidth)
                        )
                    }
                }
                .padding(.horizontal, 20)
                .padding(.top, 16)
                .padding(.bottom, 24)
            }
            .background(ReonicTheme.Colors.canvas)
            .navigationTitle("Leave with open items")
            .navigationBarTitleDisplayMode(.inline)
            .safeAreaInset(edge: .bottom) {
                VStack(spacing: 0) {
                    Divider()
                    VStack(spacing: 8) {
                        ReonicPrimaryButton(
                            title: "Send to office",
                            minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                            isDisabled: !viewModel.canConfirmForcePass,
                            action: onConfirm
                        )
                        ReonicTertiaryButton(title: "Back to checks") {
                            dismiss()
                        }
                    }
                    .padding(.horizontal, 20)
                    .padding(.top, 12)
                    .padding(.bottom, 8)
                }
                .background(ReonicTheme.Colors.canvas)
            }
        }
    }

    private func reasonRow(_ reason: ForcePassReason) -> some View {
        let isSelected = viewModel.selectedForcePassReason == reason
        return Button {
            viewModel.selectedForcePassReason = reason
        } label: {
            HStack(spacing: 12) {
                Image(systemName: isSelected ? "checkmark.circle.fill" : "circle")
                    .font(.title3)
                    .foregroundStyle(isSelected ? ReonicTheme.Colors.ink : ReonicTheme.Colors.ring)
                    .accessibilityHidden(true)
                Text(reason.label)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .frame(maxWidth: .infinity, minHeight: ReonicTheme.Metrics.minButtonHeight, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .fill(isSelected ? ReonicTheme.Colors.secondarySurface : ReonicTheme.Colors.card)
            )
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .stroke(isSelected ? ReonicTheme.Colors.ink : ReonicTheme.Colors.border,
                            lineWidth: isSelected ? 1.5 : ReonicTheme.Metrics.borderWidth)
            )
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }

    private var summaryText: String {
        let count = viewModel.result?.unresolvedIssues.count ?? 0
        if count == 0 {
            return "The office will see this as a field exception."
        }
        return "\(count) open \(count == 1 ? "item" : "items") will be noted for the planner."
    }
}
