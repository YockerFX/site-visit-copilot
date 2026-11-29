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
        .fullScreenCover(item: $viewModel.activeSlotForCamera) { slot in
            GuidedCameraView(slot: slot, viewModel: viewModel)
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
                    Text("Save and exit")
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
            .accessibilityLabel("Save and exit visit")
            .accessibilityHint("Saves your work and returns to the visit")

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
            .accessibilityLabel("Checklist progress: \(viewModel.checklist.completedRequiredCount) of \(viewModel.checklist.totalRequiredCount) required items done")
            .accessibilityHint("Opens the checklist")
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
                                        HStack(spacing: ReonicTheme.Spacing.xs) {
                                            if slot.required {
                                                Text("Required")
                                                    .font(.caption.weight(.bold))
                                                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                                            }
                                            if let category = slot.targetCategory, category != .other {
                                                ReonicCategoryBadge(equipment: category)
                                            }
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
                        Text("Which step is this photo for?")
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
                        title: "Delete photo",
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
                        title: viewModel.isRecordingAudio ? "Stop and save reason" : "Say reason",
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
                    Button("Back to step") { dismiss() }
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
                    title: "Save note",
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
            .navigationTitle("Quick note")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Discard note") { dismiss() }
                }
            }
        }
    }
}
