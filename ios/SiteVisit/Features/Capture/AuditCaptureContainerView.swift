import SwiftUI
import UIKit

struct AuditCaptureContainerView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let focusSlotId: String?
    let onSaveAndExit: () -> Void
    let onSubmitAudit: () -> Void

    @State private var isShowingChecklistOverview = false
    @State private var isShowingQuickNote = false
    @State private var quickNoteText = ""
    @State private var isShowingAllItems = false

    var body: some View {
        VStack(spacing: 0) {
            persistentTopBar

            Group {
                if !isShowingAllItems {
                    GuidedCaptureView(
                        viewModel: viewModel,
                        focusSlotId: focusSlotId,
                        onShowAllItems: { isShowingAllItems = true },
                        onSubmitAudit: onSubmitAudit
                    )
                } else {
                    switch viewModel.mode {
                    case .auto:
                        AutoCaptureView(
                            viewModel: viewModel,
                            onOpenQuickNote: { isShowingQuickNote = true },
                            onSubmitAudit: onSubmitAudit
                        )
                    case .manual:
                        ManualChecklistView(
                            viewModel: viewModel,
                            focusSlotId: focusSlotId,
                            onSubmitAudit: onSubmitAudit
                        )
                    }
                }
            }
        }
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbar(.hidden, for: .tabBar)
        .task {
            if let focusSlotId,
               let slot = viewModel.checklist.allSlots.first(where: { $0.id == focusSlotId }),
               slot.kind != .photo {
                isShowingAllItems = true
            }
            await viewModel.loadPersistedSession()
            await viewModel.startCameraPipeline()
            if let focusSlotId,
               let slot = viewModel.checklist.allSlots.first(where: { $0.id == focusSlotId }),
               slot.kind == .photo {
                viewModel.activeSlotForCamera = slot
            }
        }
        .onDisappear {
            viewModel.stopCameraPipeline()
        }
        .sheet(isPresented: $isShowingChecklistOverview) {
            ChecklistOverviewSheet(checklist: viewModel.checklist)
        }
        .sheet(item: $viewModel.activeSlotForCamera) { slot in
            SlotCameraSheet(
                slot: slot,
                viewModel: viewModel
            )
        }
        .sheet(item: $viewModel.inspectingPhoto) { photo in
            CapturedPhotoInspectorSheet(
                photo: photo,
                slots: viewModel.checklist.allSlots.filter { $0.kind == .photo },
                onReassign: { newSlotId in
                    Task { await viewModel.reassignPhoto(photoId: photo.id, toSlotId: newSlotId) }
                },
                onDelete: {
                    Task { await viewModel.deletePhoto(photoId: photo.id) }
                }
            )
        }
        .sheet(item: $viewModel.skipTargetSlot) { slot in
            SkipSlotReasonSheet(slot: slot) { reason in
                Task { await viewModel.skipSlot(slotId: slot.id, reason: reason) }
            }
        }
        .sheet(isPresented: $isShowingQuickNote) {
            QuickNoteSheet(text: $quickNoteText) {
                let text = quickNoteText
                quickNoteText = ""
                Task { await viewModel.addQuickTextNote(text, zoneId: nil) }
            }
        }
    }

    private var persistentTopBar: some View {
        HStack(spacing: 10) {
            if isShowingAllItems {
                allItemsTopBarContent
            } else {
                guidedTopBarContent
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(ReonicTheme.Colors.card)
        .overlay(alignment: .bottom) {
            Divider()
        }
    }

    @ViewBuilder
    private var guidedTopBarContent: some View {
        saveAndExitButton

        Spacer(minLength: 4)

        Button {
            isShowingAllItems = true
        } label: {
            Label("All items", systemImage: "list.bullet")
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                .frame(minHeight: 44)
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("capture.allItems")
    }

    @ViewBuilder
    private var allItemsTopBarContent: some View {
        Button {
            isShowingAllItems = false
        } label: {
            HStack(spacing: 4) {
                Image(systemName: "chevron.left")
                    .font(.subheadline.weight(.bold))
                Text("Guided")
                    .font(.subheadline.weight(.semibold))
            }
            .foregroundStyle(ReonicTheme.Colors.textPrimary)
            .padding(.horizontal, 10)
            .frame(minHeight: 44)
            .background(RoundedRectangle(cornerRadius: 10, style: .continuous).fill(ReonicTheme.Colors.neutralTint))
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Back to guided capture")
        .accessibilityIdentifier("capture.guided")

        Spacer(minLength: 4)

        modeSegmentedControl

        Spacer(minLength: 4)

        Button {
            isShowingChecklistOverview = true
        } label: {
            HStack(spacing: 5) {
                Image(systemName: "checklist")
                    .font(.caption.weight(.bold))
                Text("\(viewModel.checklist.completedRequiredCount) / \(viewModel.checklist.totalRequiredCount)")
                    .font(.subheadline.weight(.bold))
            }
            .foregroundStyle(ReonicTheme.Colors.accentIndigo)
            .padding(.horizontal, 10)
            .frame(minHeight: 44)
            .background(Capsule().fill(ReonicTheme.Colors.accentIndigoTint))
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("capture.overview")
    }

    private var saveAndExitButton: some View {
        Button {
            onSaveAndExit()
        } label: {
            HStack(spacing: 4) {
                Image(systemName: "chevron.left")
                    .font(.subheadline.weight(.bold))
                Text("Save & Exit")
                    .font(.subheadline.weight(.semibold))
            }
            .foregroundStyle(ReonicTheme.Colors.textPrimary)
            .padding(.horizontal, 10)
            .frame(minHeight: 44)
            .background(RoundedRectangle(cornerRadius: 10, style: .continuous).fill(ReonicTheme.Colors.neutralTint))
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("capture.saveExit")
    }

    private var modeSegmentedControl: some View {
        HStack(spacing: 4) {
            ForEach(CaptureMode.allCases) { mode in
                let isSelected = viewModel.mode == mode
                Button {
                    viewModel.switchMode(to: mode)
                } label: {
                    Text(mode.title)
                        .font(.subheadline.weight(.bold))
                        .foregroundStyle(isSelected ? .white : ReonicTheme.Colors.textPrimary)
                        .padding(.horizontal, 14)
                        .frame(minHeight: 38)
                        .background(
                            RoundedRectangle(cornerRadius: 9, style: .continuous)
                                .fill(isSelected ? ReonicTheme.Colors.primaryBlue : Color.clear)
                        )
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("capture.mode.\(mode.rawValue)")
                .accessibilityAddTraits(isSelected ? .isSelected : [])
            }
        }
        .padding(3)
        .background(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .fill(ReonicTheme.Colors.neutralTint)
        )
    }
}

private struct ChecklistOverviewSheet: View {
    let checklist: AuditChecklist
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                ForEach(checklist.zones) { zone in
                    Section("\(zone.title) (\(zone.completedCount)/\(zone.slots.count))") {
                        ForEach(zone.slots) { slot in
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(slot.title)
                                        .font(.subheadline.weight(.semibold))
                                    if slot.required {
                                        Text("Required")
                                            .font(.caption2.weight(.bold))
                                            .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                                    }
                                }
                                Spacer()
                                StatusBadge.forSlotStatus(slot.status)
                            }
                        }
                    }
                }
            }
            .navigationTitle("Visit Checklist")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }
}

private struct SlotCameraSheet: View {
    let slot: ChecklistSlot
    @Bindable var viewModel: AuditSessionViewModel
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                if let pending = viewModel.pendingPreviewPhoto {
                    photoPreviewContent(pending: pending)
                } else {
                    liveSlotCameraContent
                }
            }
            .navigationTitle(slot.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close") {
                        viewModel.discardPendingPhoto()
                        dismiss()
                    }
                }
            }
        }
    }

    private var liveSlotCameraContent: some View {
        VStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 6) {
                Text(slot.prompt)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                if let hint = slot.hint {
                    Text(hint)
                        .font(.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
            }
            .padding(14)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(ReonicTheme.Colors.card)

            ZStack {
                if let session = viewModel.cameraService.previewSession {
                    CameraPreviewLayerView(session: session)
                } else {
                    Color(hex: 0x111827)
                    VStack(spacing: 12) {
                        Image(systemName: "camera.viewfinder")
                            .font(.system(size: 48))
                            .foregroundStyle(.white.opacity(0.75))
                        Text("Simulator Camera Stub")
                            .font(.headline)
                            .foregroundStyle(.white)
                    }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

            VStack(spacing: 10) {
                ReonicPrimaryButton(
                    title: "Capture Photo",
                    systemImage: "camera.fill"
                ) {
                    Task { await viewModel.triggerManualShutter(slotId: slot.id) }
                }
            }
            .padding(16)
            .background(ReonicTheme.Colors.card)
        }
    }

    private func photoPreviewContent(pending: PendingPhotoPreview) -> some View {
        VStack(spacing: 16) {
            if let image = UIImage(data: pending.data) {
                Image(uiImage: image)
                    .resizable()
                    .scaledToFit()
                    .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                    .padding(.horizontal, 16)
            }
            Spacer()
            VStack(spacing: 12) {
                ReonicPrimaryButton(
                    title: "Use Photo",
                    systemImage: "checkmark.circle.fill",
                    fillColor: ReonicTheme.Colors.success
                ) {
                    Task {
                        await viewModel.confirmPendingPhoto()
                        dismiss()
                    }
                }
                ReonicSecondaryButton(title: "Retake", systemImage: "arrow.clockwise") {
                    viewModel.discardPendingPhoto()
                }
            }
            .padding(16)
        }
        .background(ReonicTheme.Colors.canvas)
    }
}

private struct CapturedPhotoInspectorSheet: View {
    let photo: CapturedPhoto
    let slots: [ChecklistSlot]
    let onReassign: (String?) -> Void
    let onDelete: () -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    if let data = try? Data(contentsOf: photo.resolvedFileURL),
                       let image = UIImage(data: data) {
                        Image(uiImage: image)
                            .resizable()
                            .scaledToFit()
                            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                    }

                    VStack(alignment: .leading, spacing: 8) {
                        Text("ASSIGN TO CHECKLIST SLOT")
                            .font(.caption.weight(.bold))
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)

                        ForEach(slots) { slot in
                            let selected = photo.slotId == slot.id
                            Button {
                                onReassign(slot.id)
                                dismiss()
                            } label: {
                                HStack {
                                    Text(slot.title)
                                        .font(.subheadline.weight(.semibold))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    Spacer()
                                    if selected {
                                        Image(systemName: "checkmark.circle.fill")
                                            .foregroundStyle(ReonicTheme.Colors.success)
                                    }
                                }
                                .padding(12)
                                .background(ReonicTheme.Colors.card)
                                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                            }
                            .buttonStyle(.plain)
                        }
                    }

                    ReonicSecondaryButton(
                        title: "Delete Photo",
                        systemImage: "trash.fill",
                        foregroundColor: ReonicTheme.Colors.danger,
                        borderColor: ReonicTheme.Colors.danger
                    ) {
                        onDelete()
                        dismiss()
                    }
                }
                .padding(16)
            }
            .background(ReonicTheme.Colors.canvas)
            .navigationTitle(photo.detectedCategory?.displayName ?? "Captured Photo")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }
}

private struct SkipSlotReasonSheet: View {
    let slot: ChecklistSlot
    let onConfirmSkip: (String) -> Void
    @Environment(\.dismiss) private var dismiss

    private let reasons = [
        "Room locked",
        "Not installed",
        "Unsafe access",
        "Homeowner absent",
        "Other"
    ]

    var body: some View {
        NavigationStack {
            VStack(spacing: 12) {
                Text("Why cannot \"\(slot.title)\" be captured?")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .frame(maxWidth: .infinity, alignment: .leading)

                ForEach(reasons, id: \.self) { reason in
                    ReonicSecondaryButton(title: reason) {
                        onConfirmSkip(reason)
                        dismiss()
                    }
                }
                Spacer()
            }
            .padding(16)
            .background(ReonicTheme.Colors.canvas)
            .navigationTitle("Cannot Capture")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
            }
        }
    }
}

private struct QuickNoteSheet: View {
    @Binding var text: String
    let onSave: () -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            VStack(spacing: 16) {
                TextEditor(text: $text)
                    .frame(minHeight: 160)
                    .padding(10)
                    .background(ReonicTheme.Colors.card)
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .overlay(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .stroke(ReonicTheme.Colors.border, lineWidth: 1)
                    )
                ReonicPrimaryButton(
                    title: "Save Note",
                    systemImage: "checkmark.circle.fill",
                    isDisabled: text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                ) {
                    onSave()
                    dismiss()
                }
                Spacer()
            }
            .padding(16)
            .background(ReonicTheme.Colors.canvas)
            .navigationTitle("Quick Field Note")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
            }
        }
    }
}
