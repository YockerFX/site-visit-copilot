import AVFoundation
import SwiftUI
import UIKit

struct AuditCaptureContainerView: View {
    @Bindable var viewModel: AuditSessionViewModel
    var syncSnapshot: SyncQueueSnapshot = .idle
    let focusSlotId: String?
    let onSaveAndExit: () -> Void
    let onSubmitAudit: () -> Void

    @Environment(\.scenePhase) private var scenePhase
    @State private var isShowingChecklistOverview = false
    @State private var isShowingQuickNote = false
    @State private var quickNoteText = ""

    var body: some View {
        GuidedStepView(
            viewModel: viewModel,
            syncSnapshot: syncSnapshot,
            onSaveAndExit: onSaveAndExit,
            onFinishVisit: onSubmitAudit,
            onShowChecklist: { isShowingChecklistOverview = true }
        )
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbar(.hidden, for: .tabBar)
        .task {
            await viewModel.loadPersistedSession()
            await viewModel.loadPlannerRequests()
            await viewModel.startCameraPipeline()
            if let focusSlotId {
                viewModel.focusStep(slotId: focusSlotId)
            } else if let firstSlot = viewModel.currentStepSlot {
                viewModel.speakTransition("Next: \(firstSlot.title)")
            }
        }
        .onDisappear {
            viewModel.stopSpeech()
            viewModel.stopCameraPipeline()
        }
        .onChange(of: scenePhase) { _, newPhase in
            switch newPhase {
            case .background:
                Task { await viewModel.handleAppDidEnterBackground() }
            case .active:
                Task { await viewModel.handleAppDidBecomeActive() }
            default:
                break
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: AVAudioSession.interruptionNotification)) { notification in
            guard let rawType = notification.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt,
                  let type = AVAudioSession.InterruptionType(rawValue: rawType) else {
                return
            }
            Task { await viewModel.handleAudioSessionInterruption(type: type) }
        }
        .sheet(isPresented: $isShowingChecklistOverview) {
            ChecklistOverviewSheet(checklist: viewModel.checklist) { selectedSlotId in
                viewModel.focusStep(slotId: selectedSlotId)
            }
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
            SkipSlotReasonSheet(
                slot: slot,
                viewModel: viewModel
            ) { reason in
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
            Button {
                onSaveAndExit()
            } label: {
                HStack(spacing: 4) {
                    Image(systemName: "chevron.left")
                        .font(.subheadline.weight(.bold))
                        .accessibilityHidden(true)
                    Text("Save & Exit")
                        .font(.subheadline.weight(.semibold))
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .padding(.horizontal, 12)
                .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
                .background(RoundedRectangle(cornerRadius: 10, style: .continuous).fill(ReonicTheme.Colors.neutralTint))
            }
            .buttonStyle(.reonicPressable)
            .accessibilityLabel("Save and Exit")
            .accessibilityHint("Saves captured photos and notes and returns to visit details")

            Spacer(minLength: 4)

            modeSegmentedControl

            Spacer(minLength: 4)

            Button {
                isShowingChecklistOverview = true
            } label: {
                HStack(spacing: 5) {
                    Image(systemName: "checklist")
                        .font(.caption.weight(.bold))
                        .accessibilityHidden(true)
                    Text("\(viewModel.checklist.completedRequiredCount) / \(viewModel.checklist.totalRequiredCount)")
                        .font(.subheadline.weight(.bold))
                }
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                .padding(.horizontal, 12)
                .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
                .background(Capsule().fill(ReonicTheme.Colors.accentIndigoTint))
            }
            .buttonStyle(.reonicPressable)
            .accessibilityLabel("Checklist progress: \(viewModel.checklist.completedRequiredCount) of \(viewModel.checklist.totalRequiredCount) required items completed")
            .accessibilityHint("Opens full visit checklist overview")
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(ReonicTheme.Colors.card)
        .overlay(alignment: .bottom) {
            Divider()
        }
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
                        .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
                        .background(
                            RoundedRectangle(cornerRadius: 9, style: .continuous)
                                .fill(isSelected ? ReonicTheme.Colors.primaryBlue : Color.clear)
                        )
                }
                .buttonStyle(.reonicPressable)
                .accessibilityLabel("\(mode.title) capture mode")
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
    let onSelectSlot: (String) -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                ForEach(checklist.zones) { zone in
                    Section("\(zone.title) (\(zone.completedCount)/\(zone.slots.count))") {
                        ForEach(zone.slots) { slot in
                            Button {
                                onSelectSlot(slot.id)
                                dismiss()
                            } label: {
                                HStack {
                                    VStack(alignment: .leading, spacing: 2) {
                                        Text(slot.title)
                                            .font(.system(size: 18, weight: .bold))
                                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                        if slot.required {
                                            Text("Required")
                                                .font(.caption.weight(.bold))
                                                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                                        }
                                    }
                                    Spacer()
                                    StatusBadge.forSlotStatus(slot.status)
                                }
                                .padding(.vertical, 4)
                            }
                            .buttonStyle(.reonicPressable)
                        }
                    }
                }
            }
            .navigationTitle("Visit checklist")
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
            .navigationTitle(slot.displayTitle)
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
        let coaching = GuidedStepPlanner.referenceIllustration(for: slot).coachingHint

        return VStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 6) {
                Text(slot.prompt)
                    .font(.system(size: 20, weight: .bold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                HStack(spacing: 8) {
                    Image(systemName: "viewfinder")
                        .font(.system(size: 16, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                    Text(coaching.phrase)
                        .font(.system(size: 17, weight: .semibold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                }
            }
            .padding(14)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.white)

            ZStack {
                if let session = viewModel.cameraService.previewSession {
                    CameraPreviewLayerView(session: session)
                } else {
                    Color(hex: 0x111827)
                    VStack(spacing: 12) {
                        Image(systemName: "camera.viewfinder")
                            .font(.system(size: 48))
                            .foregroundStyle(.white.opacity(0.85))
                        Text(coaching.phrase)
                            .font(.system(size: 20, weight: .bold))
                            .foregroundStyle(.white)
                    }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

            VStack(spacing: 10) {
                ReonicPrimaryButton(
                    title: "Take photo",
                    systemImage: "camera.fill",
                    minHeight: ReonicTheme.Metrics.fieldButtonHeight
                ) {
                    Task { await viewModel.triggerManualShutter(slotId: slot.id) }
                }
                ReonicSecondaryButton(
                    title: viewModel.isTorchEnabled ? "Torch: On" : "Torch: Off",
                    systemImage: viewModel.isTorchEnabled ? "flashlight.on.fill" : "flashlight.off.fill",
                    minHeight: 56
                ) {
                    viewModel.toggleTorch()
                }
            }
            .padding(16)
            .background(Color.white)
        }
    }

    private func photoPreviewContent(pending: PendingPhotoPreview) -> some View {
        let decision = viewModel.postShotDecision

        return VStack(spacing: 16) {
            if let decision, !decision.passed {
                HStack(alignment: .top, spacing: 12) {
                    Image(systemName: "exclamationmark.triangle.fill")
                        .font(.system(size: 26, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.warning)
                        .accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 6) {
                        Text(decision.message ?? "Photo is not clear enough. Try once more.")
                            .font(.system(size: 21, weight: .bold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .fixedSize(horizontal: false, vertical: true)
                        if let hint = decision.coachingHint {
                            Text(hint.phrase)
                                .font(.system(size: 18, weight: .semibold))
                                .foregroundStyle(ReonicTheme.Colors.textPrimary.opacity(0.8))
                        }
                    }
                }
                .padding(16)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(ReonicTheme.Colors.warningTint)
                .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 14, style: .continuous)
                        .stroke(ReonicTheme.Colors.warning, lineWidth: 2)
                )
                .padding(.horizontal, 16)
                .padding(.top, 12)
            }

            if let image = UIImage(data: pending.data) {
                Image(uiImage: image)
                    .resizable()
                    .scaledToFit()
                    .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                    .padding(.horizontal, 16)
            }

            Spacer()

            VStack(spacing: 12) {
                if let decision, !decision.passed {
                    // Onfido pattern: Retake is the big primary button; Keep anyway only after 2nd attempt.
                    ReonicPrimaryButton(
                        title: "Retake",
                        systemImage: "arrow.clockwise",
                        fillColor: ReonicTheme.Colors.primaryBlue,
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight
                    ) {
                        viewModel.discardPendingPhoto()
                    }

                    if decision.canKeepAnyway {
                        Button {
                            Task {
                                await viewModel.keepAnywayPendingPhoto()
                                dismiss()
                            }
                        } label: {
                            Text("Keep anyway")
                                .font(.system(size: 17, weight: .semibold))
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                .underline()
                                .padding(.vertical, 8)
                        }
                        .buttonStyle(.reonicPressable)
                    }
                } else {
                    ReonicPrimaryButton(
                        title: "Use photo",
                        systemImage: "checkmark.circle.fill",
                        fillColor: ReonicTheme.Colors.success,
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight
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
            }
            .padding(16)
        }
        .background(Color.white)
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
                                        .lineLimit(nil)
                                    Spacer()
                                    if selected {
                                        Image(systemName: "checkmark.circle.fill")
                                            .foregroundStyle(ReonicTheme.Colors.success)
                                            .accessibilityHidden(true)
                                    }
                                }
                                .padding(12)
                                .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
                                .background(ReonicTheme.Colors.card)
                                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                            }
                            .buttonStyle(.reonicPressable)
                            .accessibilityAddTraits(selected ? .isSelected : [])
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
            .navigationTitle(photo.detectedCategory?.displayName ?? "Captured photo")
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
    @Bindable var viewModel: AuditSessionViewModel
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
            ScrollView {
                VStack(spacing: 12) {
                    Text("Why can't you do \"\(slot.title)\" now?")
                        .font(.system(size: 22, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .fixedSize(horizontal: false, vertical: true)

                    ReonicPrimaryButton(
                        title: viewModel.isRecordingAudio ? "Stop & use spoken reason" : "Speak reason",
                        systemImage: viewModel.isRecordingAudio ? "stop.circle.fill" : "mic.fill",
                        fillColor: viewModel.isRecordingAudio ? ReonicTheme.Colors.danger : ReonicTheme.Colors.textPrimary,
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight
                    ) {
                        Task {
                            let wasRecording = viewModel.isRecordingAudio
                            await viewModel.toggleAudioRecording(zoneId: slot.zoneId, slotId: slot.id)
                            if wasRecording {
                                let spoken = viewModel.audioNotes.last?.transcriptPreview?.trimmingCharacters(in: .whitespacesAndNewlines)
                                let reason = (spoken?.isEmpty == false) ? spoken! : "Spoken reason recorded"
                                onConfirmSkip(reason)
                                dismiss()
                            }
                        }
                    }

                    ForEach(reasons, id: \.self) { reason in
                        ReonicSecondaryButton(
                            title: reason,
                            minHeight: 64
                        ) {
                            onConfirmSkip(reason)
                            dismiss()
                        }
                    }
                }
                .padding(16)
            }
            .background(Color.white)
            .navigationTitle("Can't do this now")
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
            .navigationTitle("Quick field note")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
            }
        }
    }
}
