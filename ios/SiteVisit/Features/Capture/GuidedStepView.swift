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
                .padding(.horizontal, 18)
                .padding(.top, 16)
                .padding(.bottom, 24)
            }
            .background(Color.white)

            fixedBottomActionBar
        }
        .background(Color.white)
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
            HStack(spacing: 10) {
                Button {
                    viewModel.stopSpeech()
                    onSaveAndExit()
                } label: {
                    HStack(spacing: 4) {
                        Image(systemName: "chevron.left")
                            .font(.system(size: 17, weight: .bold))
                            .accessibilityHidden(true)
                        Text("Back")
                            .font(.system(size: 17, weight: .bold))
                    }
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .padding(.horizontal, 10)
                    .frame(minHeight: 48)
                    .background(
                        RoundedRectangle(cornerRadius: 10, style: .continuous)
                            .fill(ReonicTheme.Colors.neutralTint)
                    )
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Save and go back")

                Button {
                    viewModel.stopSpeech()
                    onShowChecklist()
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: strip.systemImage)
                            .font(.system(size: 16, weight: .bold))
                            .foregroundStyle(stripColor(for: strip.tone))
                            .accessibilityHidden(true)
                        Text(strip.text)
                            .font(.system(size: 17, weight: .bold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .lineLimit(2)
                            .multilineTextAlignment(.leading)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    .padding(.horizontal, 10)
                    .padding(.vertical, 6)
                    .frame(maxWidth: .infinity, minHeight: 48, alignment: .leading)
                    .background(
                        RoundedRectangle(cornerRadius: 10, style: .continuous)
                            .fill(stripTint(for: strip.tone))
                    )
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Visit progress: \(strip.text)")
                .accessibilityHint("Opens full checklist")

                Button {
                    viewModel.toggleSpeechMute()
                } label: {
                    HStack(spacing: 4) {
                        Image(systemName: viewModel.isSpeechMuted ? "speaker.slash.fill" : "speaker.wave.2.fill")
                            .font(.system(size: 17, weight: .bold))
                        Text(viewModel.isSpeechMuted ? "Muted" : "Voice")
                            .font(.system(size: 15, weight: .bold))
                    }
                    .foregroundStyle(viewModel.isSpeechMuted ? ReonicTheme.Colors.textSecondary : ReonicTheme.Colors.textPrimary)
                    .padding(.horizontal, 10)
                    .frame(minHeight: 48)
                    .background(
                        RoundedRectangle(cornerRadius: 10, style: .continuous)
                            .fill(ReonicTheme.Colors.neutralTint)
                    )
                }
                .buttonStyle(.plain)
                .accessibilityLabel(viewModel.isSpeechMuted ? "Unmute spoken guidance" : "Mute spoken guidance")
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .background(Color.white)

            Divider()
        }
    }

    // MARK: - Planner Requests Banner (P1-3)

    private var plannerRequestsBanner: some View {
        VStack(alignment: .leading, spacing: 10) {
            ForEach(viewModel.plannerRequests) { request in
                HStack(alignment: .top, spacing: 12) {
                    Image(systemName: "bell.badge.fill")
                        .font(.system(size: 24, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.danger)
                        .accessibilityHidden(true)

                    VStack(alignment: .leading, spacing: 8) {
                        Text(LeaveSiteGateBuilder.plannerRequestDisplayText(prompt: request.instruction))
                            .font(.system(size: 20, weight: .bold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .fixedSize(horizontal: false, vertical: true)

                        if let slotId = request.slotId {
                            Button {
                                viewModel.focusStep(slotId: slotId)
                            } label: {
                                Label("Do it now", systemImage: "arrow.right.circle.fill")
                                    .font(.system(size: 18, weight: .bold))
                                    .foregroundStyle(.white)
                                    .padding(.horizontal, 16)
                                    .frame(minHeight: 52)
                                    .background(
                                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                                            .fill(ReonicTheme.Colors.danger)
                                    )
                            }
                            .buttonStyle(.plain)
                        }
                    }
                }
                .padding(14)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(ReonicTheme.Colors.dangerTint)
                .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 14, style: .continuous)
                        .stroke(ReonicTheme.Colors.danger, lineWidth: 2)
                )
            }
        }
    }

    // MARK: - Confirmation & Talk Feedback Banners

    private func confirmationBanner(message: String) -> some View {
        HStack(spacing: 10) {
            Image(systemName: "checkmark.circle.fill")
                .font(.system(size: 24, weight: .bold))
                .foregroundStyle(ReonicTheme.Colors.success)
                .accessibilityHidden(true)
            Text(message)
                .font(.system(size: 20, weight: .bold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(ReonicTheme.Colors.successTint)
        .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 14, style: .continuous)
                .stroke(ReonicTheme.Colors.success, lineWidth: 1.5)
        )
        .accessibilityElement(children: .combine)
    }

    private var recordingStatusCard: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 10) {
                Circle()
                    .fill(ReonicTheme.Colors.danger)
                    .frame(width: 16, height: 16)
                Text("Recording")
                    .font(.system(size: 22, weight: .bold))
                    .foregroundStyle(ReonicTheme.Colors.danger)
                Spacer()
                Text(formattedDuration(viewModel.audioDurationSeconds))
                    .font(.system(size: 22, weight: .bold, design: .monospaced))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
            }

            if let live = viewModel.liveTranscriptText, !live.isEmpty {
                Text(live)
                    .font(.system(size: 20, weight: .semibold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(ReonicTheme.Colors.dangerTint)
        .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 14, style: .continuous)
                .stroke(ReonicTheme.Colors.danger, lineWidth: 2)
        )
        .accessibilityElement(children: .combine)
    }

    private func talkReadBackCard(text: String, isRecovery: Bool) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: isRecovery ? "exclamationmark.bubble.fill" : "quote.bubble.fill")
                .font(.system(size: 22, weight: .bold))
                .foregroundStyle(isRecovery ? ReonicTheme.Colors.warning : ReonicTheme.Colors.primaryBlue)
                .accessibilityHidden(true)
            Text(text)
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(isRecovery ? ReonicTheme.Colors.warningTint : ReonicTheme.DomainColors.electricalTint)
        .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 14, style: .continuous)
                .stroke(isRecovery ? ReonicTheme.Colors.warning : ReonicTheme.Colors.primaryBlue, lineWidth: 1.5)
        )
        .accessibilityElement(children: .combine)
    }

    // MARK: - Step Instruction Content

    private func stepInstructionContent(for slot: ChecklistSlot) -> some View {
        let illustration = GuidedStepPlanner.referenceIllustration(for: slot)

        return VStack(alignment: .leading, spacing: 16) {
            // Headline: 28-34 pt bold
            Text("Next: \(slot.title)")
                .font(.system(size: 30, weight: .bold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .lineLimit(nil)
                .fixedSize(horizontal: false, vertical: true)

            // Reference illustration + fixed coaching hint
            HStack(spacing: 16) {
                Image(systemName: illustration.systemImage)
                    .font(.system(size: 44, weight: .bold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .frame(width: 76, height: 76)
                    .background(ReonicTheme.Colors.neutralTint)
                    .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
                    .accessibilityHidden(true)

                VStack(alignment: .leading, spacing: 6) {
                    Text(slot.required ? "REQUIRED STEP" : "OPTIONAL STEP")
                        .font(.system(size: 14, weight: .bold))
                        .foregroundStyle(slot.required ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.textSecondary)

                    Label(illustration.coachingHint.phrase, systemImage: "viewfinder")
                        .font(.system(size: 18, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .padding(14)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.white)
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 16, style: .continuous)
                    .stroke(ReonicTheme.Colors.textPrimary.opacity(0.25), lineWidth: 1.5)
            )

            // Instruction (>= 20 pt bold-ish, near-black on white)
            Text(slot.prompt)
                .font(.system(size: 22, weight: .semibold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .lineLimit(nil)
                .fixedSize(horizontal: false, vertical: true)

            if let hint = slot.hint, !hint.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                Text(hint)
                    .font(.system(size: 18, weight: .medium))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary.opacity(0.8))
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
            }

            // Inline input for number / freetext slots
            if slot.kind == .number {
                HStack(spacing: 10) {
                    TextField("Enter number", text: $numericInputText)
                        .keyboardType(.decimalPad)
                        .font(.system(size: 22, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .padding(14)
                        .background(ReonicTheme.Colors.neutralTint)
                        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                    if let unit = slot.unit {
                        Text(unit)
                            .font(.system(size: 22, weight: .bold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    }
                }
            } else if slot.kind == .freetext {
                TextField("Type a short note or tap Talk below", text: $freetextInputText, axis: .vertical)
                    .lineLimit(2...4)
                    .font(.system(size: 20, weight: .semibold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .padding(14)
                    .background(ReonicTheme.Colors.neutralTint)
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            }

            // "Can't do this now" link/button for every item
            Button {
                viewModel.stopSpeech()
                viewModel.skipTargetSlot = slot
            } label: {
                HStack(spacing: 8) {
                    Image(systemName: "forward.end.fill")
                        .font(.system(size: 18, weight: .bold))
                        .accessibilityHidden(true)
                    Text("Can't do this now")
                        .font(.system(size: 19, weight: .bold))
                }
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .padding(.vertical, 12)
                .padding(.horizontal, 14)
                .frame(maxWidth: .infinity, minHeight: 56)
                .background(ReonicTheme.Colors.neutralTint)
                .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Can't do this now for \(slot.title)")
        }
    }

    private var allStepsCompleteContent: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 12) {
                Image(systemName: "checkmark.seal.fill")
                    .font(.system(size: 40, weight: .bold))
                    .foregroundStyle(ReonicTheme.Colors.success)
                Text("All steps complete")
                    .font(.system(size: 30, weight: .bold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
            }

            Text("Tap Finish visit to run the final check before you leave.")
                .font(.system(size: 21, weight: .semibold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.vertical, 12)
    }

    // MARK: - Fixed Bottom Action Buttons (>= 76 pt tall)

    private var fixedBottomActionBar: some View {
        VStack(spacing: 10) {
            Divider()

            VStack(spacing: 10) {
                if let slot = viewModel.currentStepSlot {
                    primaryActionButtons(for: slot)
                    talkButton(for: slot)
                } else {
                    ReonicPrimaryButton(
                        title: "Finish visit",
                        systemImage: "checkmark.circle.fill",
                        fillColor: ReonicTheme.Colors.success,
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight
                    ) {
                        viewModel.stopSpeech()
                        onFinishVisit()
                    }
                }

                if viewModel.currentStepSlot != nil {
                    Button {
                        viewModel.stopSpeech()
                        onFinishVisit()
                    } label: {
                        HStack(spacing: 6) {
                            Image(systemName: "flag.checkered")
                                .font(.system(size: 16, weight: .bold))
                                .accessibilityHidden(true)
                            Text("Finish visit")
                                .font(.system(size: 18, weight: .bold))
                        }
                        .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                        .frame(maxWidth: .infinity, minHeight: 48)
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(.horizontal, 16)
            .padding(.bottom, 12)
        }
        .background(Color.white)
    }

    @ViewBuilder
    private func primaryActionButtons(for slot: ChecklistSlot) -> some View {
        switch slot.kind {
        case .photo:
            ReonicPrimaryButton(
                title: "Take photo",
                systemImage: "camera.fill",
                fillColor: ReonicTheme.Colors.primaryBlue,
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
                        fillColor: ReonicTheme.Colors.primaryBlue,
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight
                    ) {
                        Task { await viewModel.updateChoice(slotId: slot.id, choice: choice) }
                    }
                }
            }

        case .number:
            ReonicPrimaryButton(
                title: "Save answer",
                systemImage: "checkmark.circle.fill",
                fillColor: ReonicTheme.Colors.primaryBlue,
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
                systemImage: "checkmark.circle.fill",
                fillColor: ReonicTheme.Colors.primaryBlue,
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

    private func talkButton(for slot: ChecklistSlot) -> some View {
        let isRec = viewModel.isRecordingAudio
        return ReonicPrimaryButton(
            title: isRec ? "Stop talking · \(formattedDuration(viewModel.audioDurationSeconds))" : "Talk",
            systemImage: isRec ? "stop.circle.fill" : "mic.fill",
            fillColor: isRec ? ReonicTheme.Colors.danger : ReonicTheme.Colors.textPrimary,
            minHeight: ReonicTheme.Metrics.fieldButtonHeight
        ) {
            Task {
                await viewModel.toggleAudioRecording(zoneId: slot.zoneId, slotId: slot.id)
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
        case .sending: return ReonicTheme.Colors.primaryBlue
        case .offline: return ReonicTheme.Colors.warning
        case .failed: return ReonicTheme.Colors.danger
        }
    }

    private func stripTint(for tone: StatusStripTone) -> Color {
        switch tone {
        case .saved: return ReonicTheme.Colors.successTint
        case .sending: return ReonicTheme.DomainColors.electricalTint
        case .offline: return ReonicTheme.Colors.warningTint
        case .failed: return ReonicTheme.Colors.dangerTint
        }
    }

    private func formattedDuration(_ duration: TimeInterval) -> String {
        let total = max(0, Int(duration.rounded(.down)))
        return String(format: "%02d:%02d", total / 60, total % 60)
    }
}
