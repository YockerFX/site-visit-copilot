import SwiftUI

struct AuditCaptureContainerView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let apiClient: APIClient?
    let focusSlotId: String?
    let onSaveAndExit: () -> Void
    let onSubmitAudit: () -> Void

    @State private var isShowingQuickNoteSheet = false

    var body: some View {
        ZStack {
            if viewModel.mode == .auto {
                AutoCaptureView(
                    viewModel: viewModel,
                    onSaveAndExit: onSaveAndExit,
                    onOpenChecklist: { viewModel.switchMode(to: .manual) },
                    onOpenQuickNote: { isShowingQuickNoteSheet = true },
                    onSubmitAudit: onSubmitAudit
                )
            } else {
                checklistScreen
            }
        }
        .navigationBarBackButtonHidden(true)
        // Checklist mode uses the outer stack's bar; a nested NavigationStack here reset the whole
        // Today path, so "Switch to checklist" threw Uwe back to the visit list.
        .toolbar(viewModel.mode == .auto ? .hidden : .visible, for: .navigationBar)
        .toolbar(.hidden, for: .tabBar)
        .task {
            await viewModel.loadPersistedSession()
            if viewModel.mode == .auto {
                await viewModel.startCameraPipeline()
                await viewModel.startContinuousWalkthroughAudioIfNeeded()
            }
        }
        .onDisappear {
            viewModel.stopCameraPipeline()
        }
        .fullScreenCover(item: $viewModel.activeSlotForCamera) { slot in
            GuidedCameraView(slot: slot, viewModel: viewModel)
        }
        .sheet(item: $viewModel.inspectingPhoto) { photo in
            CapturedPhotoInspectorSheet(
                photo: photo,
                slots: viewModel.checklist.allSlots.filter { $0.kind == .photo },
                onAssignSlot: { slotId in
                    Task { await viewModel.reassignPhoto(photoId: photo.id, toSlotId: slotId) }
                },
                onDelete: {
                    Task { await viewModel.deletePhoto(photoId: photo.id) }
                }
            )
        }
        .sheet(isPresented: $isShowingQuickNoteSheet) {
            QuickNoteSheet { text in
                Task { await viewModel.addQuickTextNote(text, zoneId: nil) }
            }
        }
    }

    private var checklistScreen: some View {
        ManualChecklistView(
            viewModel: viewModel,
            apiClient: apiClient,
            focusSlotId: focusSlotId,
            showBottomSubmitButton: true,
            onSubmitAudit: onSubmitAudit
        )
        .navigationTitle("Checklist")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .topBarLeading) {
                Button("Done") {
                    onSaveAndExit()
                }
                .accessibilityIdentifier("checklist.done")
            }
            ToolbarItem(placement: .principal) {
                Picker("Mode", selection: Binding(
                    get: { viewModel.mode },
                    set: { viewModel.switchMode(to: $0) }
                )) {
                    Text("Walkthrough").tag(CaptureMode.auto)
                    Text("Checklist").tag(CaptureMode.manual)
                }
                .pickerStyle(.segmented)
                .frame(width: 210)
                .accessibilityIdentifier("capture.modePicker")
            }
            ToolbarItem(placement: .topBarTrailing) {
                Button {
                    Task { await viewModel.toggleAudioRecording(zoneId: nil, slotId: nil) }
                } label: {
                    Image(systemName: viewModel.isRecordingAudio ? "stop.circle.fill" : "mic")
                        .foregroundStyle(viewModel.isRecordingAudio ? ReonicTheme.Colors.danger : ReonicTheme.Colors.primaryBlue)
                }
                .accessibilityLabel(viewModel.isRecordingAudio ? "Stop recording" : "Record note")
                .accessibilityIdentifier("checklist.record")
            }
        }
    }
}

// MARK: - Captured Photo Inspector Sheet (Native iOS Form)

private struct CapturedPhotoInspectorSheet: View {
    let photo: CapturedPhoto
    let slots: [ChecklistSlot]
    let onAssignSlot: (String?) -> Void
    let onDelete: () -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    LocalPhotoImage(url: photo.resolvedFileURL, contentMode: .fit)
                        .frame(maxWidth: .infinity)
                        .frame(height: 240)
                        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                }
                .listRowInsets(EdgeInsets(top: 8, leading: 8, bottom: 8, trailing: 8))

                Section("Assign to Checklist Slot (Optional)") {
                    Button {
                        onAssignSlot(nil)
                        dismiss()
                    } label: {
                        HStack {
                            Text("Let Backend Gemini Vision Auto-Sort")
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            Spacer()
                            if photo.slotId == nil {
                                Image(systemName: "checkmark")
                                    .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                            }
                        }
                    }
                    .buttonStyle(.plain)

                    ForEach(slots) { slot in
                        Button {
                            onAssignSlot(slot.id)
                            dismiss()
                        } label: {
                            HStack {
                                Text(slot.title)
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                Spacer()
                                if photo.slotId == slot.id {
                                    Image(systemName: "checkmark")
                                        .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                                }
                            }
                        }
                        .buttonStyle(.plain)
                    }
                }

                Section {
                    Button("Delete Photo", role: .destructive) {
                        onDelete()
                        dismiss()
                    }
                }
            }
            .navigationTitle("Photo Details")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }
}

// MARK: - Quick Note Sheet

private struct QuickNoteSheet: View {
    let onSave: (String) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var text = ""

    var body: some View {
        NavigationStack {
            Form {
                Section("Quick Site Note") {
                    TextField("Enter observation or customer request...", text: $text, axis: .vertical)
                        .lineLimit(4...8)
                }
            }
            .navigationTitle("Add Note")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        onSave(text)
                        dismiss()
                    }
                    .disabled(text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    .fontWeight(.semibold)
                }
            }
        }
    }
}
