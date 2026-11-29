import SwiftUI
import UIKit

struct ManualChecklistView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let focusSlotId: String?
    let onSubmitAudit: () -> Void

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if viewModel.isRecordingAudio {
                        WaveformCard(
                            isRecording: true,
                            elapsedSeconds: viewModel.audioDurationSeconds,
                            meterLevel: viewModel.audioMeterLevel,
                            title: "Recording Zone Note — Tap Stop When Done"
                        )
                    }

                    ForEach(viewModel.checklist.zones) { zone in
                        zoneSection(zone)
                    }

                    audioNotesSection
                }
                .padding(.horizontal, 16)
                .padding(.top, 14)
                .padding(.bottom, 28)
            }
            .background(ReonicTheme.Colors.canvas)
            .safeAreaInset(edge: .bottom) {
                stickySubmitBar
            }
            .onAppear {
                if let focusSlotId {
                    proxy.scrollTo(focusSlotId, anchor: .center)
                }
            }
        }
    }

    private func zoneSection(_ zone: ChecklistZone) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .center) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(zone.title)
                        .font(.title3.weight(.bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Text("\(zone.completedCount) / \(zone.slots.count) done")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }

                Spacer()

                let recordingThisZone = viewModel.isRecordingAudio && viewModel.activeRecordingZoneId == zone.id
                Button {
                    Task { await viewModel.toggleAudioRecording(zoneId: zone.id, slotId: nil) }
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: recordingThisZone ? "stop.circle.fill" : "mic.fill")
                        Text(recordingThisZone ? "Stop Note" : "Zone Audio")
                    }
                    .font(.caption.weight(.bold))
                    .foregroundStyle(recordingThisZone ? .white : ReonicTheme.Colors.accentIndigo)
                    .padding(.horizontal, 12)
                    .frame(minHeight: 48)
                    .background(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .fill(recordingThisZone ? ReonicTheme.Colors.danger : ReonicTheme.Colors.accentIndigoTint)
                    )
                }
                .buttonStyle(.plain)
            }

            ForEach(zone.slots) { slot in
                ChecklistSlotCard(
                    slot: slot,
                    photos: viewModel.capturedPhotos.filter { $0.slotId == slot.id },
                    onTakePhoto: {
                        viewModel.activeSlotForCamera = slot
                    },
                    onSkip: {
                        viewModel.skipTargetSlot = slot
                    },
                    onInspectPhoto: { photo in
                        viewModel.inspectingPhoto = photo
                    },
                    onSelectChoice: { choice in
                        Task { await viewModel.updateChoice(slotId: slot.id, choice: choice) }
                    },
                    onChangeNumber: { value in
                        Task { await viewModel.updateNumber(slotId: slot.id, value: value) }
                    },
                    onChangeText: { text in
                        Task { await viewModel.updateText(slotId: slot.id, text: text) }
                    },
                    onToggleAudio: {
                        Task { await viewModel.toggleAudioRecording(zoneId: zone.id, slotId: slot.id) }
                    }
                )
                .id(slot.id)
            }
        }
    }

    private var audioNotesSection: some View {
        ReonicAccentCard {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Label("Visit Audio Notes (\(viewModel.audioNotes.count))", systemImage: "waveform")
                        .font(.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Spacer()
                }

                if viewModel.audioNotes.isEmpty {
                    Text("No voice notes recorded yet. Tap Record Audio Note in any zone or below.")
                        .font(.subheadline)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                } else {
                    ForEach(viewModel.audioNotes) { note in
                        HStack(spacing: 10) {
                            Image(systemName: "waveform.circle.fill")
                                .font(.title2)
                                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                            VStack(alignment: .leading, spacing: 2) {
                                Text("Voice Note • \(Int(note.durationSeconds.rounded()))s")
                                    .font(.subheadline.weight(.semibold))
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                if let preview = note.transcriptPreview, !preview.isEmpty {
                                    Text(preview)
                                        .font(.caption)
                                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                }
                            }
                            Spacer()
                            StatusBadge(
                                title: note.syncState == .synced ? "Synced" : "Saved",
                                systemImage: "checkmark.circle.fill",
                                foreground: ReonicTheme.Colors.success,
                                background: ReonicTheme.Colors.successTint
                            )
                        }
                        .padding(10)
                        .background(ReonicTheme.Colors.canvas)
                        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                    }
                }

                if viewModel.isTranscribingAudio {
                    HStack(spacing: 8) {
                        ProgressView()
                            .controlSize(.small)
                        Text("Transcribing voice note with Gradium STT...")
                            .font(.caption.weight(.medium))
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }

                if let notice = viewModel.audioTranscriptionNotice {
                    Label(notice, systemImage: "exclamationmark.triangle.fill")
                        .font(.caption)
                        .foregroundStyle(ReonicTheme.Colors.warning)
                }

                ReonicSecondaryButton(
                    title: viewModel.isRecordingAudio ? "Stop Recording Audio Note" : "Record Visit Audio Note",
                    systemImage: viewModel.isRecordingAudio ? "stop.circle.fill" : "mic.fill",
                    foregroundColor: viewModel.isRecordingAudio ? ReonicTheme.Colors.danger : ReonicTheme.Colors.textPrimary,
                    borderColor: viewModel.isRecordingAudio ? ReonicTheme.Colors.danger : ReonicTheme.Colors.border
                ) {
                    Task { await viewModel.toggleAudioRecording(zoneId: nil, slotId: nil) }
                }
            }
        }
    }

    private var stickySubmitBar: some View {
        VStack(spacing: 0) {
            Divider()
            let photoCount = viewModel.capturedPhotos.count
            let audioCount = viewModel.audioNotes.count
            ReonicPrimaryButton(
                title: "Submit Audit (\(photoCount) photos, \(audioCount) notes)",
                systemImage: "paperplane.fill",
                minHeight: ReonicTheme.Metrics.primaryCTAHeight,
                isDisabled: !viewModel.canSubmit,
                action: onSubmitAudit
            )
            .padding(.horizontal, 16)
            .padding(.top, 12)
            .padding(.bottom, 12)
        }
        .background(ReonicTheme.Colors.card)
    }
}

private struct ChecklistSlotCard: View {
    let slot: ChecklistSlot
    let photos: [CapturedPhoto]
    let onTakePhoto: () -> Void
    let onSkip: () -> Void
    let onInspectPhoto: (CapturedPhoto) -> Void
    let onSelectChoice: (String) -> Void
    let onChangeNumber: (Double?) -> Void
    let onChangeText: (String) -> Void
    let onToggleAudio: () -> Void

    @State private var numberInput: String = ""
    @State private var textInput: String = ""

    var body: some View {
        ReonicAccentCard(accentColor: accentColor) {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .top, spacing: 8) {
                    VStack(alignment: .leading, spacing: 3) {
                        HStack(spacing: 6) {
                            Text(slot.title)
                                .font(.headline)
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            if slot.required {
                                Text("REQUIRED")
                                    .font(.caption2.weight(.bold))
                                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                                    .padding(.horizontal, 6)
                                    .padding(.vertical, 2)
                                    .background(Capsule().fill(ReonicTheme.Colors.accentIndigoTint))
                            }
                        }
                        Text(slot.prompt)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                    Spacer()
                    StatusBadge.forSlotStatus(slot.status)
                }

                if let skipReason = slot.skipReason, slot.status == .skipped {
                    Text("Skipped: \(skipReason)")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.warning)
                }

                switch slot.kind {
                case .photo:
                    photoSlotControls
                case .choice:
                    choiceSlotControls
                case .number:
                    numberSlotControls
                case .freetext, .audio:
                    freetextSlotControls
                }
            }
        }
        .onAppear {
            if let numeric = slot.numericAnswer {
                numberInput = String(numeric)
            }
            if let text = slot.textAnswer {
                textInput = text
            }
        }
    }

    private var photoSlotControls: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !photos.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        ForEach(photos) { photo in
                            Button {
                                onInspectPhoto(photo)
                            } label: {
                                if let data = try? Data(contentsOf: photo.resolvedFileURL),
                                   let image = UIImage(data: data) {
                                    Image(uiImage: image)
                                        .resizable()
                                        .scaledToFill()
                                        .frame(width: 68, height: 68)
                                        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                                } else {
                                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                                        .fill(ReonicTheme.Colors.neutralTint)
                                        .frame(width: 68, height: 68)
                                        .overlay(Image(systemName: "photo"))
                                }
                            }
                            .buttonStyle(.plain)
                        }
                    }
                }
            }

            HStack(spacing: 10) {
                ReonicDashedActionButton(
                    title: photos.isEmpty ? "Add Photo" : "Add / Retake Photo",
                    systemImage: "plus",
                    action: onTakePhoto
                )

                Button(action: onSkip) {
                    Text("Skip")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .frame(width: 66, height: 52)
                        .background(
                            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                                .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
                        )
                }
                .buttonStyle(.plain)
            }
        }
    }

    private var choiceSlotControls: some View {
        VStack(spacing: 8) {
            ForEach(slot.choices, id: \.self) { choice in
                let isSelected = slot.selectedChoice == choice
                Button {
                    onSelectChoice(choice)
                } label: {
                    HStack(spacing: 12) {
                        ReonicRadioIndicator(isSelected: isSelected)
                        Text(choice)
                            .font(.subheadline.weight(isSelected ? .semibold : .regular))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        Spacer()
                    }
                    .padding(.horizontal, 12)
                    .frame(maxWidth: .infinity, minHeight: 46, alignment: .leading)
                    .background(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .fill(isSelected ? ReonicTheme.Colors.accentIndigoTint.opacity(0.6) : ReonicTheme.Colors.fill)
                    )
                }
                .buttonStyle(.plain)
            }
        }
    }

    private var numberSlotControls: some View {
        HStack(spacing: 10) {
            TextField("Enter value", text: $numberInput)
                .keyboardType(.decimalPad)
                .font(.title3.weight(.semibold))
                .padding(.horizontal, 14)
                .frame(height: 56)
                .background(ReonicTheme.Colors.canvas)
                .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 12, style: .continuous)
                        .stroke(ReonicTheme.Colors.border, lineWidth: 1)
                )
                .onChange(of: numberInput) { _, newValue in
                    let normalized = newValue.replacingOccurrences(of: ",", with: ".")
                    onChangeNumber(Double(normalized))
                }

            if let unit = slot.unit {
                Text(unit)
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .padding(.horizontal, 12)
                    .frame(height: 56)
                    .background(ReonicTheme.Colors.neutralTint)
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            }
        }
    }

    private var freetextSlotControls: some View {
        VStack(spacing: 10) {
            TextField("Add field notes...", text: $textInput, axis: .vertical)
                .lineLimit(3...6)
                .padding(12)
                .background(ReonicTheme.Colors.canvas)
                .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 12, style: .continuous)
                        .stroke(ReonicTheme.Colors.border, lineWidth: 1)
                )
                .onChange(of: textInput) { _, newValue in
                    onChangeText(newValue)
                }

            ReonicSecondaryButton(
                title: "Record Audio Note",
                systemImage: "mic.fill",
                minHeight: 52,
                action: onToggleAudio
            )
        }
    }

    private var accentColor: Color {
        switch slot.status {
        case .captured, .verified: return ReonicTheme.Colors.success
        case .retakeNeeded: return ReonicTheme.Colors.danger
        case .skipped: return ReonicTheme.Colors.warning
        case .pending: return ReonicTheme.Colors.border
        }
    }
}
