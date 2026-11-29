import AVFoundation
import SwiftUI

struct AuditCaptureContainerView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let apiClient: APIClient?
    let focusSlotId: String?
    let onSaveAndExit: () -> Void
    let onSubmitAudit: () -> Void

    @State private var isShowingQuickNoteSheet = false
    @State private var isShowingChecklistSheet = false
    @State private var hasAppearedOnce = false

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
        .onAppear {
            if hasAppearedOnce, viewModel.mode == .auto, !viewModel.cameraService.isRunning {
                Task {
                    await viewModel.startCameraPipeline()
                }
            }
            hasAppearedOnce = true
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
        .sheet(item: $viewModel.inspectingAudioNote) { note in
            AudioNoteInspectorSheet(
                note: note,
                onUpdateTranscript: { transcript in
                    Task { await viewModel.updateAudioNoteTranscript(noteId: note.id, transcript: transcript) }
                },
                onDelete: {
                    Task { await viewModel.deleteAudioNote(noteId: note.id) }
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
                    onRequestCameraForSlot: { slot in
                        isShowingChecklistSheet = false
                        Task { @MainActor in
                            try? await Task.sleep(for: .milliseconds(300))
                            viewModel.activeSlotForCamera = slot
                        }
                    },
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

// MARK: - Audio Note Inspector Sheet

private struct AudioNoteInspectorSheet: View {
    let note: AudioNote
    let onUpdateTranscript: (String) -> Void
    let onDelete: () -> Void

    @Environment(\.dismiss) private var dismiss
    @State private var transcriptText: String
    @State private var player: AVAudioPlayer?
    @State private var isPlaying = false
    @State private var playbackError: String?

    init(
        note: AudioNote,
        onUpdateTranscript: @escaping (String) -> Void,
        onDelete: @escaping () -> Void
    ) {
        self.note = note
        self.onUpdateTranscript = onUpdateTranscript
        self.onDelete = onDelete
        _transcriptText = State(initialValue: note.transcriptPreview ?? "")
    }

    private var durationLabel: String {
        let total = max(0, Int(note.durationSeconds.rounded()))
        return String(format: "%d:%02d", total / 60, total % 60)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Recording") {
                    HStack {
                        Label(durationLabel, systemImage: "waveform")
                            .font(.headline.monospacedDigit())
                        Spacer()
                        Text(note.capturedAt.formatted(date: .abbreviated, time: .shortened))
                            .font(.caption)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }

                    Button {
                        togglePlayback()
                    } label: {
                        Label(
                            isPlaying ? "Stop Playback" : "Play Recording",
                            systemImage: isPlaying ? "stop.circle.fill" : "play.circle.fill"
                        )
                        .font(.body.weight(.semibold))
                    }

                    if let playbackError {
                        Text(playbackError)
                            .font(.caption)
                            .foregroundStyle(ReonicTheme.Colors.warning)
                    }
                }

                Section("Transcript / Note") {
                    TextField("No transcript yet", text: $transcriptText, axis: .vertical)
                        .lineLimit(3...8)
                }

                Section {
                    Button("Delete Voice Note", role: .destructive) {
                        stopPlayback()
                        onDelete()
                        dismiss()
                    }
                }
            }
            .navigationTitle("Voice Note")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") {
                        stopPlayback()
                        onUpdateTranscript(transcriptText)
                        dismiss()
                    }
                }
            }
            .onDisappear {
                stopPlayback()
            }
        }
    }

    private func togglePlayback() {
        if isPlaying {
            stopPlayback()
            return
        }
        playbackError = nil
        do {
            try AVAudioSession.sharedInstance().setCategory(.playback, mode: .default)
            try AVAudioSession.sharedInstance().setActive(true)
            let audioPlayer = try AVAudioPlayer(contentsOf: note.resolvedFileURL)
            audioPlayer.prepareToPlay()
            audioPlayer.play()
            player = audioPlayer
            isPlaying = true
        } catch {
            playbackError = "Could not play audio: \(error.localizedDescription)"
            isPlaying = false
        }
    }

    private func stopPlayback() {
        player?.stop()
        player = nil
        isPlaying = false
    }
}
