import SwiftUI

struct GuidedStepView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let syncSnapshot: SyncQueueSnapshot
    let onSaveAndExit: () -> Void
    let onFinishVisit: () -> Void
    let onShowChecklist: () -> Void

    @State private var numericInputText = ""
    @State private var freetextInputText = ""

    var body: some View {
        VStack(spacing: 0) {
            topStatusStrip

            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if !viewModel.plannerRequests.isEmpty {
                        plannerRequestsBanner
                    }

                    if let notice = viewModel.stepNotice {
                        noticeBanner(message: notice)
                    }

                    if let confirmation = viewModel.lastStepConfirmationMessage {
                        confirmationBanner(message: confirmation)
                    }

                    if viewModel.isRecordingAudio {
                        recordingStatusCard
                    } else if let readBack = viewModel.lastTalkReadBack {
                        talkReadBackCard(text: readBack, isRecovery: false)
                    } else if let notice = viewModel.audioTranscriptionNotice {
                        talkReadBackCard(text: notice, isRecovery: true)
                    }

                    if let slot = viewModel.currentStepSlot {
                        stepInstructionContent(for: slot)
                    } else {
                        allStepsCompleteContent
                    }
                }
                .padding(.horizontal, 20)
                .padding(.top, 16)
                .padding(.bottom, 24)
            }
            .background(ReonicTheme.Colors.canvas)

            fixedBottomActionBar
        }
        .background(ReonicTheme.Colors.canvas)
        .simultaneousGesture(
            TapGesture().onEnded {
                viewModel.stopSpeech()
            }
        )
        .onChange(of: viewModel.currentStepSlot?.id) { _, newId in
            syncTextFields(for: newId)
        }
        .onAppear {
            syncTextFields(for: viewModel.currentStepSlot?.id)
        }
    }

    // MARK: - Top Status Strip (Fixed)

    private var topStatusStrip: some View {
        let progress = viewModel.stepProgress
        let strip = GuidedStepPlanner.statusStrip(
            completed: progress.completed,
            total: progress.total,
            snapshot: syncSnapshot
        )

        return VStack(spacing: 0) {
            ViewThatFits(in: .horizontal) {
                HStack(spacing: 8) {
                    backChip
                    progressChip(strip: strip)
                    voiceChip
                }
                VStack(spacing: 8) {
                    HStack(spacing: 8) {
                        backChip
                        Spacer(minLength: 0)
                        voiceChip
                    }
                    progressChip(strip: strip)
                }
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .background(ReonicTheme.Colors.canvas)

            Divider()
        }
    }

    private var backChip: some View {
        Button {
            viewModel.stopSpeech()
            onSaveAndExit()
        } label: {
            HStack(spacing: 4) {
                Image(systemName: "chevron.left")
                    .font(.body.weight(.semibold))
                    .accessibilityHidden(true)
                Text("Back")
                    .font(ReonicTheme.Typography.bodyStrong)
            }
            .foregroundStyle(ReonicTheme.Colors.textPrimary)
            .padding(.horizontal, 12)
            .frame(minHeight: 48)
            .background(Capsule().fill(ReonicTheme.Colors.secondarySurface))
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Save and go back")
    }

    private func progressChip(strip: VisitStatusStrip) -> some View {
        Button {
            viewModel.stopSpeech()
            onShowChecklist()
        } label: {
            HStack(spacing: 8) {
                Image(systemName: strip.systemImage)
                    .font(.body.weight(.semibold))
                    .foregroundStyle(stripColor(for: strip.tone))
                    .accessibilityHidden(true)
                Text(strip.text)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(2)
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 6)
            .frame(maxWidth: .infinity, minHeight: 48, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .fill(ReonicTheme.Colors.secondarySurface)
            )
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Visit progress: \(strip.text)")
        .accessibilityHint("Opens full checklist")
    }

    private var voiceChip: some View {
        Button {
            viewModel.toggleSpeechMute()
        } label: {
            Image(systemName: viewModel.isSpeechMuted ? "speaker.slash.fill" : "speaker.wave.2.fill")
                .font(.body.weight(.semibold))
                .foregroundStyle(viewModel.isSpeechMuted ? ReonicTheme.Colors.textSecondary : ReonicTheme.Colors.textPrimary)
                .frame(minWidth: 48, minHeight: 48)
                .background(Circle().fill(ReonicTheme.Colors.secondarySurface))
        }
        .buttonStyle(.plain)
        .accessibilityLabel(viewModel.isSpeechMuted ? "Unmute spoken guidance" : "Mute spoken guidance")
    }

    // MARK: - Planner Requests Banner

    private var plannerRequestsBanner: some View {
        VStack(alignment: .leading, spacing: 10) {
            ForEach(viewModel.plannerRequests) { request in
                ReonicCard {
                    HStack(alignment: .top, spacing: 12) {
                        Image(systemName: "bell")
                            .font(.title3.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .accessibilityHidden(true)

                        VStack(alignment: .leading, spacing: 12) {
                            Text(LeaveSiteGateBuilder.plannerRequestDisplayText(prompt: request.instruction))
                                .font(ReonicTheme.Typography.bodyStrong)
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                .fixedSize(horizontal: false, vertical: true)

                            if let slotId = request.slotId {
                                ReonicPrimaryButton(
                                    title: "Do it now",
                                    minHeight: ReonicTheme.Metrics.minButtonHeight
                                ) {
                                    viewModel.focusStep(slotId: slotId)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // MARK: - Confirmation & Talk Feedback Banners

    private func confirmationBanner(message: String) -> some View {
        ReonicCard {
            HStack(spacing: 10) {
                Image(systemName: "checkmark.circle.fill")
                    .font(.title3)
                    .foregroundStyle(ReonicTheme.Colors.success)
                    .accessibilityHidden(true)
                Text(message)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .combine)
    }

    private func noticeBanner(message: String) -> some View {
        ReonicCard {
            HStack(spacing: 10) {
                Image(systemName: "info.circle")
                    .font(.title3)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .accessibilityHidden(true)
                Text(message)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .combine)
    }

    private var recordingStatusCard: some View {
        ReonicCard {
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 10) {
                    Circle()
                        .fill(ReonicTheme.Colors.danger)
                        .frame(width: 12, height: 12)
                        .accessibilityHidden(true)
                    Text("Recording")
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Spacer()
                    Text(formattedDuration(viewModel.audioDurationSeconds))
                        .font(.system(.title3, design: .monospaced).weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                }

                if let live = viewModel.liveTranscriptText, !live.isEmpty {
                    Text(live)
                        .font(ReonicTheme.Typography.body)
                        .foregroundStyle(ReonicTheme.Colors.textBody)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
        .accessibilityElement(children: .combine)
    }

    private func talkReadBackCard(text: String, isRecovery: Bool) -> some View {
        ReonicCard {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: isRecovery ? "exclamationmark.triangle" : "text.bubble")
                    .font(.title3)
                    .foregroundStyle(isRecovery ? ReonicTheme.Colors.warning : ReonicTheme.Colors.textSecondary)
                    .accessibilityHidden(true)
                Text(text)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .combine)
    }

    // MARK: - Step Instruction Content

    private func stepInstructionContent(for slot: ChecklistSlot) -> some View {
        let illustration = GuidedStepPlanner.referenceIllustration(for: slot)

        return VStack(alignment: .leading, spacing: 16) {
            VStack(alignment: .leading, spacing: 6) {
                Text(slot.required ? "REQUIRED STEP" : "OPTIONAL STEP")
                    .reonicEyebrow()
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)

                Text("Next: \(slot.title)")
                    .reonicHeadline()
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
            }

            ReonicCard {
                VStack(alignment: .leading, spacing: 14) {
                    Text(slot.prompt)
                        .font(ReonicTheme.Typography.instruction)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)

                    if let hint = slot.hint, !hint.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                        Text(hint)
                            .font(ReonicTheme.Typography.body)
                            .foregroundStyle(ReonicTheme.Colors.textBody)
                            .lineLimit(nil)
                            .fixedSize(horizontal: false, vertical: true)
                    }

                    HStack(spacing: 10) {
                        Image(systemName: illustration.systemImage)
                            .font(.title3)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .accessibilityHidden(true)
                        Text(illustration.coachingHint.phrase)
                            .font(ReonicTheme.Typography.bodyStrong)
                            .foregroundStyle(ReonicTheme.Colors.textBody)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
            }

            if slot.kind == .number {
                HStack(spacing: 10) {
                    TextField("Enter number", text: $numericInputText)
                        .keyboardType(.decimalPad)
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .padding(14)
                        .background(inputBackground)
                    if let unit = slot.unit {
                        Text(unit)
                            .font(ReonicTheme.Typography.title)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    }
                }
            } else if slot.kind == .freetext {
                TextField("Type a short note or tap Talk below", text: $freetextInputText, axis: .vertical)
                    .lineLimit(2...4)
                    .font(ReonicTheme.Typography.body)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .padding(14)
                    .background(inputBackground)
            }
        }
    }

    private var inputBackground: some View {
        RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
            .fill(ReonicTheme.Colors.card)
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .stroke(ReonicTheme.Colors.ring, lineWidth: ReonicTheme.Metrics.borderWidth)
            )
    }

    private var allStepsCompleteContent: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("All steps complete")
                .reonicHeadline()
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)

            Text("Finish the visit to run the final check before you leave.")
                .font(ReonicTheme.Typography.instruction)
                .foregroundStyle(ReonicTheme.Colors.textBody)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.vertical, 12)
    }

    // MARK: - Fixed Bottom Action Buttons (76 pt field buttons)

    private var fixedBottomActionBar: some View {
        VStack(spacing: 0) {
            Divider()

            VStack(spacing: 8) {
                if let slot = viewModel.currentStepSlot {
                    primaryActionButtons(for: slot)
                    talkButton(for: slot)
                    HStack(spacing: 8) {
                        ReonicTertiaryButton(
                            title: "Skip step",
                            minHeight: 48,
                            accessibilityLabelText: "Skip step, can't do this now for \(slot.title)"
                        ) {
                            viewModel.stopSpeech()
                            viewModel.skipTargetSlot = slot
                        }
                        ReonicTertiaryButton(title: "Finish visit", minHeight: 48) {
                            viewModel.stopSpeech()
                            onFinishVisit()
                        }
                    }
                } else {
                    ReonicPrimaryButton(
                        title: "Finish visit",
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight
                    ) {
                        viewModel.stopSpeech()
                        onFinishVisit()
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 10)
            .padding(.bottom, 8)
        }
        .background(ReonicTheme.Colors.canvas)
    }

    @ViewBuilder
    private func primaryActionButtons(for slot: ChecklistSlot) -> some View {
        switch slot.kind {
        case .photo:
            ReonicPrimaryButton(
                title: "Take photo",
                systemImage: "camera.fill",
                minHeight: ReonicTheme.Metrics.fieldButtonHeight
            ) {
                viewModel.stopSpeech()
                viewModel.activeSlotForCamera = slot
            }

        case .choice:
            VStack(spacing: 10) {
                ForEach(slot.choices, id: \.self) { choice in
                    ReonicPrimaryButton(
                        title: choice,
                        systemImage: slot.selectedChoice == choice ? "checkmark.circle.fill" : "circle",
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight
                    ) {
                        Task { await viewModel.updateChoice(slotId: slot.id, choice: choice) }
                    }
                }
            }

        case .number:
            ReonicPrimaryButton(
                title: "Save answer",
                minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                isDisabled: Double(numericInputText.replacingOccurrences(of: ",", with: ".")) == nil
            ) {
                let parsed = Double(numericInputText.replacingOccurrences(of: ",", with: "."))
                Task {
                    await viewModel.updateNumber(slotId: slot.id, value: parsed)
                    viewModel.focusStep(slotId: nil)
                }
            }

        case .freetext:
            ReonicPrimaryButton(
                title: "Save note",
                minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                isDisabled: freetextInputText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            ) {
                let text = freetextInputText
                Task {
                    await viewModel.updateText(slotId: slot.id, text: text)
                    viewModel.focusStep(slotId: nil)
                }
            }

        case .audio:
            EmptyView()
        }
    }

    @ViewBuilder
    private func talkButton(for slot: ChecklistSlot) -> some View {
        if viewModel.isRecordingAudio {
            ReonicPrimaryButton(
                title: "Stop \u{00B7} \(formattedDuration(viewModel.audioDurationSeconds))",
                systemImage: "stop.circle.fill",
                fillColor: ReonicTheme.Colors.danger,
                minHeight: ReonicTheme.Metrics.fieldButtonHeight
            ) {
                Task { await viewModel.toggleAudioRecording(zoneId: slot.zoneId, slotId: slot.id) }
            }
        } else {
            ReonicSecondaryButton(
                title: "Talk",
                systemImage: "mic.fill",
                minHeight: ReonicTheme.Metrics.fieldButtonHeight
            ) {
                Task { await viewModel.toggleAudioRecording(zoneId: slot.zoneId, slotId: slot.id) }
            }
        }
    }

    // MARK: - Helpers

    private func syncTextFields(for slotId: String?) {
        guard let slotId,
              let slot = viewModel.checklist.allSlots.first(where: { $0.id == slotId }) else {
            numericInputText = ""
            freetextInputText = ""
            return
        }
        numericInputText = slot.numericAnswer.map { String($0) } ?? ""
        freetextInputText = slot.textAnswer ?? ""
    }

    private func stripColor(for tone: StatusStripTone) -> Color {
        switch tone {
        case .saved: return ReonicTheme.Colors.success
        case .sending: return ReonicTheme.Colors.textPrimary
        case .offline: return ReonicTheme.Colors.warning
        case .failed: return ReonicTheme.Colors.danger
        }
    }

    private func formattedDuration(_ duration: TimeInterval) -> String {
        let total = max(0, Int(duration.rounded(.down)))
        return String(format: "%02d:%02d", total / 60, total % 60)
    }
}
