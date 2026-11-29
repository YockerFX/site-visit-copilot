import SwiftUI

struct AuditCaptureContainerView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let apiClient: APIClient?
    let focusSlotId: String?
    let onSaveAndExit: () -> Void
    let onSubmitAudit: () -> Void

    @State private var isShowingQuickNoteSheet = false
    @State private var isShowingChecklistSheet = false

    var body: some View {
        ZStack {
            if viewModel.mode == .auto {
                AutoCaptureView(
                    viewModel: viewModel,
                    onSaveAndExit: onSaveAndExit,
                    onOpenChecklist: { isShowingChecklistSheet = true },
                    onOpenQuickNote: { isShowingQuickNoteSheet = true },
                    onSubmitAudit: onSubmitAudit
                )
            } else {
                checklistScreen
            }
        }
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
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
        .sheet(item: $viewModel.activeSlotForCamera) { slot in
            SlotCameraSheet(viewModel: viewModel, slot: slot)
        }
        .sheet(item: $viewModel.inspectingPhoto) { photo in
            CapturedPhotoInspectorSheet(
                photo: photo,
                slots: viewModel.checklist.allSlots.filter { $0.kind == .photo },
                onUpdateDescription: { description in
                    Task { await viewModel.updatePhotoDescription(photoId: photo.id, description: description) }
                },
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
        .sheet(isPresented: $isShowingChecklistSheet) {
            NavigationStack {
                ManualChecklistView(
                    viewModel: viewModel,
                    apiClient: apiClient,
                    focusSlotId: focusSlotId,
                    showBottomSubmitButton: false,
                    onSubmitAudit: {
                        isShowingChecklistSheet = false
                        onSubmitAudit()
                    }
                )
                .navigationTitle("Checklist")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("Done") {
                            isShowingChecklistSheet = false
                        }
                    }
                }
            }
        }
    }

    private var checklistScreen: some View {
        NavigationStack {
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
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        Task { await viewModel.toggleAudioRecording(zoneId: nil, slotId: nil) }
                    } label: {
                        Image(systemName: viewModel.isRecordingAudio ? "stop.circle.fill" : "mic")
                            .foregroundStyle(viewModel.isRecordingAudio ? ReonicTheme.Colors.danger : ReonicTheme.Colors.primaryBlue)
                    }
                    .accessibilityLabel(viewModel.isRecordingAudio ? "Stop recording" : "Record note")
                }
            }
        }
    }
}

// MARK: - Single-Slot Camera Sheet (Used when taking a photo for a specific Checklist slot)

private struct SlotCameraSheet: View {
    @Bindable var viewModel: AuditSessionViewModel
    let slot: ChecklistSlot
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ZStack {
                Color.black.ignoresSafeArea()

                if let pending = viewModel.pendingPreviewPhoto,
                   let image = UIImage(data: pending.data) {
                    VStack(spacing: 0) {
                        Image(uiImage: image)
                            .resizable()
                            .scaledToFit()
                            .frame(maxWidth: .infinity, maxHeight: .infinity)

                        HStack(spacing: 12) {
                            ReonicSecondaryButton(title: "Retake", systemImage: "arrow.counterclockwise") {
                                viewModel.discardPendingPhoto()
                            }
                            ReonicPrimaryButton(title: "Use Photo", systemImage: "checkmark") {
                                Task {
                                    await viewModel.confirmPendingPhoto()
                                    dismiss()
                                }
                            }
                        }
                        .padding(16)
                        .background(ReonicTheme.Colors.card)
                    }
                } else {
                    cameraPreview

                    VStack {
                        Spacer()

                        VStack(spacing: 16) {
                            Text(slot.title)
                                .font(.headline)
                                .foregroundStyle(.white)
                                .multilineTextAlignment(.center)
                                .padding(.horizontal, 20)

                            Button {
                                Task { await viewModel.triggerManualShutter(slotId: slot.id) }
                            } label: {
                                ZStack {
                                    Circle()
                                        .strokeBorder(.white, lineWidth: 4)
                                        .frame(width: 74, height: 74)
                                    Circle()
                                        .fill(.white)
                                        .frame(width: 60, height: 60)
                                }
                            }
                            .buttonStyle(ReonicTactileButtonStyle())
                            .accessibilityLabel("Capture photo")
                        }
                        .padding(.bottom, 32)
                    }
                }
            }
            .navigationTitle(slot.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbarBackground(.black.opacity(0.6), for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") {
                        viewModel.discardPendingPhoto()
                        dismiss()
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        viewModel.toggleTorch()
                    } label: {
                        Image(systemName: viewModel.isTorchEnabled ? "bolt.fill" : "bolt.slash")
                    }
                }
            }
            .task {
                await viewModel.cameraService.start()
            }
            .onDisappear {
                if viewModel.mode == .manual {
                    viewModel.stopCameraPipeline()
                }
            }
        }
    }

    @ViewBuilder
    private var cameraPreview: some View {
        if let session = viewModel.cameraService.previewSession {
            CameraPreviewLayerView(session: session)
                .ignoresSafeArea()
        } else {
            VStack(spacing: 12) {
                Image(systemName: "camera.viewfinder")
                    .font(.system(size: 52, weight: .light))
                    .foregroundStyle(.white.opacity(0.6))
                Text("Simulator Camera Preview")
                    .font(.subheadline)
                    .foregroundStyle(.white.opacity(0.75))
            }
        }
    }
}

// MARK: - Captured Photo Inspector Sheet (Native iOS Form)

private struct CapturedPhotoInspectorSheet: View {
    let photo: CapturedPhoto
    let slots: [ChecklistSlot]
    let onUpdateDescription: (String?) -> Void
    let onAssignSlot: (String?) -> Void
    let onDelete: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var descriptionText: String

    init(
        photo: CapturedPhoto,
        slots: [ChecklistSlot],
        onUpdateDescription: @escaping (String?) -> Void,
        onAssignSlot: @escaping (String?) -> Void,
        onDelete: @escaping () -> Void
    ) {
        self.photo = photo
        self.slots = slots
        self.onUpdateDescription = onUpdateDescription
        self.onAssignSlot = onAssignSlot
        self.onDelete = onDelete
        _descriptionText = State(initialValue: photo.description ?? photo.dynamicLabel ?? "")
    }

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

                Section("Description") {
                    TextField("No description", text: $descriptionText, axis: .vertical)
                        .lineLimit(2...4)
                }

                Section("Assign to Checklist Slot (Optional)") {
                    Button {
                        onUpdateDescription(descriptionText)
                        onAssignSlot(nil)
                        dismiss()
                    } label: {
                        HStack {
                            Text("None")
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
                            onUpdateDescription(descriptionText)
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
                    Button("Done") {
                        onUpdateDescription(descriptionText)
                        dismiss()
                    }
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
