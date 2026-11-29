import SwiftUI

struct ForcePassSheetView: View {
    @Bindable var viewModel: AuditReviewViewModel
    let onConfirm: () -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xl) {
                    ReonicScreenHeader(title: "Why are you leaving?", subtitle: summaryText)

                    VStack(spacing: ReonicTheme.Spacing.sm) {
                        ForEach(ForcePassReason.selectableReasons) { reason in
                            reasonRow(reason)
                        }
                    }

                    VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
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
                        .padding(ReonicTheme.Spacing.md)
                        .background(ReonicTheme.Colors.card)
                        .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
                        .overlay(
                            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                                .stroke(ReonicTheme.Colors.border, lineWidth: ReonicTheme.Metrics.borderWidth)
                        )
                    }
                }
                .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
                .padding(.top, ReonicTheme.Spacing.xl)
                .padding(.bottom, ReonicTheme.Spacing.xl)
            }
            .background(ReonicTheme.Colors.canvas)
            .scrollDismissesKeyboard(.interactively)
            .toolbar(.hidden, for: .navigationBar)
            .safeAreaInset(edge: .bottom) {
                VStack(spacing: 0) {
                    Divider()
                    VStack(spacing: ReonicTheme.Spacing.xs) {
                        if let hint = confirmHint {
                            Text(hint)
                                .font(ReonicTheme.Typography.caption)
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                .frame(maxWidth: .infinity, alignment: .leading)
                        }
                        ReonicPrimaryButton(
                            title: "Send to office",
                            minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                            isDisabled: !viewModel.canConfirmForcePass,
                            action: onConfirm
                        )
                        ReonicTertiaryButton(title: "Back to open items") {
                            dismiss()
                        }
                    }
                    .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
                    .padding(.top, ReonicTheme.Spacing.sm)
                    .padding(.bottom, ReonicTheme.Spacing.xs)
                }
                .background(ReonicTheme.Colors.canvas)
            }
        }
        .presentationDragIndicator(.visible)
    }

    /// Says why "Send to office" is disabled, right above the button.
    private var confirmHint: String? {
        guard !viewModel.canConfirmForcePass else { return nil }
        if viewModel.selectedForcePassReason == nil {
            return "Choose a reason to continue."
        }
        return "Add a short note to continue."
    }

    private func reasonRow(_ reason: ForcePassReason) -> some View {
        let isSelected = viewModel.selectedForcePassReason == reason
        return Button {
            viewModel.selectedForcePassReason = reason
        } label: {
            HStack(spacing: ReonicTheme.Spacing.sm) {
                Image(systemName: isSelected ? "checkmark.circle.fill" : "circle")
                    .font(.title3)
                    .foregroundStyle(isSelected ? ReonicTheme.Colors.ink : ReonicTheme.Colors.chevron)
                    .accessibilityHidden(true)
                Text(reason.label)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, ReonicTheme.Spacing.md)
            .padding(.vertical, ReonicTheme.Spacing.sm)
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
        .buttonStyle(.reonicPressable)
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }

    private var summaryText: String {
        let count = viewModel.result?.unresolvedIssues.count ?? 0
        if count == 0 {
            return "The planner will see you left with open items."
        }
        return "\(count) open \(count == 1 ? "item" : "items") will be noted for the planner."
    }
}
