import SwiftUI

struct ForcePassSheetView: View {
    @Bindable var viewModel: AuditReviewViewModel
    let onConfirm: () -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section("Reason for Field Exception") {
                    ForEach(ForcePassReason.allCases) { reason in
                        Button {
                            viewModel.selectedForcePassReason = reason
                        } label: {
                            HStack {
                                Text(reason.label)
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                Spacer()
                                if viewModel.selectedForcePassReason == reason {
                                    Image(systemName: "checkmark")
                                        .font(.body.weight(.semibold))
                                        .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                                }
                            }
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityIdentifier("forcePass.reason.\(reason.rawValue)")
                        .accessibilityAddTraits(viewModel.selectedForcePassReason == reason ? .isSelected : [])
                    }
                }

                Section("Note for Planner") {
                    TextField(
                        viewModel.selectedForcePassReason == .other
                            ? "Explain why this item could not be completed (required)..."
                            : "Optional clarification for the office planner...",
                        text: $viewModel.forcePassNote,
                        axis: .vertical
                    )
                    .lineLimit(3...6)
                    .accessibilityIdentifier("forcePass.note")
                }

                Section {
                    Toggle("I confirm these items were checked on site", isOn: $viewModel.forcePassConfirmed)
                        .accessibilityIdentifier("forcePass.confirmToggle")
                }

                Section {
                    ReonicPrimaryButton(
                        title: "Confirm & Submit Visit",
                        systemImage: "checkmark.shield.fill",
                        tint: ReonicTheme.Colors.warning,
                        isDisabled: !viewModel.canConfirmForcePass,
                        action: onConfirm
                    )
                    .accessibilityIdentifier("forcePass.confirm")
                    .listRowInsets(EdgeInsets(top: 4, leading: 0, bottom: 4, trailing: 0))
                    .listRowBackground(Color.clear)
                }
            }
            .navigationTitle("Field Exception")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                        .accessibilityIdentifier("forcePass.back")
                }
            }
        }
    }
}
