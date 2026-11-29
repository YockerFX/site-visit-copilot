import SwiftUI

struct GuidedStepView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let syncSnapshot: SyncQueueSnapshot
    let onSaveAndExit: () -> Void
    let onFinishVisit: () -> Void
    let onShowChecklist: () -> Void

    @State private var numericInputText = ""
    @State private var freetextInputText = ""
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    var body: some View {
        VStack(spacing: 0) {
            topStatusStrip

            ScrollView {
                VStack(alignment: .leading, spacing: ReonicTheme.Spacing.md) {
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
                .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
                .padding(.top, ReonicTheme.Spacing.md)
                .padding(.bottom, ReonicTheme.Spacing.xl)
            }
            .background(ReonicTheme.Colors.canvas)
        }
        .background(ReonicTheme.Colors.canvas)
        // Pinned actions: the scroll content is inset above them, so nothing is ever clipped underneath.
        .safeAreaInset(edge: .bottom, spacing: 0) {
            fixedBottomActionBar
        }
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

    // MARK: - Top bar (fixed): back, voice, step progress

    private var topStatusStrip: some View {
        let progress = viewModel.stepProgress
        let strip = GuidedStepPlanner.statusStrip(
            completed: progress.completed,
            total: progress.total,
            snapshot: syncSnapshot
        )

        return VStack(spacing: 0) {
            VStack(spacing: ReonicTheme.Spacing.xxs) {
                HStack(spacing: ReonicTheme.Spacing.xs) {
                    backButton
                    Spacer(minLength: 0)
                    voiceButton
                }
                progressBlock(strip: strip, completed: progress.completed, total: progress.total)
            }
            .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
            .padding(.top, ReonicTheme.Spacing.xxs)
            .padding(.bottom, ReonicTheme.Spacing.sm)
            .background(ReonicTheme.Colors.canvas)

            Divider()
        }
    }

    private var backButton: some View {
        Button {
            viewModel.stopSpeech()
            onSaveAndExit()
        } label: {
            HStack(spacing: ReonicTheme.Spacing.xxs) {
                Image(systemName: "chevron.left")
                    .font(.body.weight(.semibold))
                    .accessibilityHidden(true)
                Text("Back")
                    .font(ReonicTheme.Typography.bodyStrong)
            }
            .foregroundStyle(ReonicTheme.Colors.textPrimary)
            .frame(minHeight: ReonicTheme.Metrics.minTouchTarget + 4, alignment: .leading)
            .contentShape(Rectangle())
        }
        .buttonStyle(.reonicPressable)
        .accessibilityLabel("Save and go back")
    }

    /// Tapping the progress block opens the full checklist.
    private func progressBlock(strip: VisitStatusStrip, completed: Int, total: Int) -> some View {
        let stepText = GuidedStepPlanner.stepLabel(completed: completed, total: total)
        return Button {
            viewModel.stopSpeech()
            onShowChecklist()
        } label: {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
                HStack(alignment: .firstTextBaseline, spacing: ReonicTheme.Spacing.xs) {
                    Text(stepText)
                        .font(ReonicTheme.Typography.bodyStrong)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Spacer(minLength: ReonicTheme.Spacing.xs)
                    Image(systemName: strip.systemImage)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(stripColor(for: strip.tone))
                        .accessibilityHidden(true)
                    Text(strip.syncText)
                        .font(ReonicTheme.Typography.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .multilineTextAlignment(.trailing)
                        .fixedSize(horizontal: false, vertical: true)
                }
                ReonicSegmentedProgress(completed: completed, total: total)
            }
            .padding(.vertical, ReonicTheme.Spacing.xs)
            .contentShape(Rectangle())
        }
        .buttonStyle(.reonicPressable)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Visit progress: \(stepText), \(strip.syncText)")
        .accessibilityHint("Opens full checklist")
        .accessibilityAddTraits(.isButton)
    }

    private var voiceButton: some View {
        Button {
            viewModel.toggleSpeechMute()
        } label: {
            Image(systemName: viewModel.isSpeechMuted ? "speaker.slash.fill" : "speaker.wave.2.fill")
                .font(.body.weight(.semibold))
                .foregroundStyle(viewModel.isSpeechMuted ? ReonicTheme.Colors.textSecondary : ReonicTheme.Colors.textPrimary)
                .frame(minWidth: 48, minHeight: 48)
                .background(Circle().fill(ReonicTheme.Colors.secondarySurface))
        }
        .buttonStyle(.reonicPressable)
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

        return VStack(alignment: .leading, spacing: ReonicTheme.Spacing.md) {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xxs) {
                Text(slot.required ? "Required step" : "Optional step")
                    .font(ReonicTheme.Typography.label)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)

                Text(slot.displayTitle)
                    .reonicHeadline()
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityAddTraits(.isHeader)
            }

            if slot.kind == .photo {
                referencePreviewCard(illustration: illustration)
            }

            ReonicCard {
                VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
                    Text(slot.prompt)
                        .font(ReonicTheme.Typography.instruction)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)

                    if let hint = slot.hint, !hint.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                        Text(hint)
                            .font(ReonicTheme.Typography.caption)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .lineLimit(nil)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
            }

            if slot.kind == .number {
                HStack(spacing: ReonicTheme.Spacing.sm) {
                    TextField("Enter number", text: $numericInputText)
                        .keyboardType(.decimalPad)
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .padding(ReonicTheme.Spacing.md)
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
                    .padding(ReonicTheme.Spacing.md)
                    .background(inputBackground)
            }
        }
    }

    /// Photo steps show a calm framing guide where the camera opens. The real camera is a full-screen
    /// capture view, so this card is a reference, not a live feed.
    private func referencePreviewCard(illustration: (systemImage: String, coachingHint: CoachingHint)) -> some View {
        #if targetEnvironment(simulator)
        let caption = "Camera preview"
        #else
        let caption = "The camera opens when you tap Take photo"
        #endif
        // Compact and flexible: at accessibility text sizes the icon and caption drop away so the
        // instruction text keeps the space.
        let isLargeText = dynamicTypeSize.isAccessibilitySize
        return VStack(spacing: ReonicTheme.Spacing.xs) {
            if !isLargeText {
                Image(systemName: illustration.systemImage)
                    .font(.title)
                    .foregroundStyle(ReonicTheme.Colors.chevron)
                    .accessibilityHidden(true)
            }
            Text(illustration.coachingHint.phrase)
                .font(ReonicTheme.Typography.bodyStrong)
                .foregroundStyle(ReonicTheme.Colors.textBody)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
            if !isLargeText {
                Text(caption)
                    .font(ReonicTheme.Typography.caption)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(ReonicTheme.Spacing.md)
        .frame(maxWidth: .infinity, minHeight: isLargeText ? 0 : 140)
        .background(ReonicTheme.Colors.secondarySurface)
        .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                .stroke(ReonicTheme.Colors.border, lineWidth: ReonicTheme.Metrics.borderWidth)
        )
        .accessibilityElement(children: .combine)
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
                .accessibilityAddTraits(.isHeader)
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
        ReonicBottomBar {
            VStack(spacing: 8) {
                if let slot = viewModel.currentStepSlot {
                    primaryActionButtons(for: slot)
                    talkButton(for: slot)
                    HStack(spacing: 8) {
                        ReonicTertiaryButton(
                            title: "Skip step",
                            minHeight: ReonicTheme.Metrics.minTouchTarget + 4,
                            accessibilityLabelText: "Skip step, can't do this now for \(slot.title)"
                        ) {
                            viewModel.stopSpeech()
                            viewModel.skipTargetSlot = slot
                        }
                        ReonicTertiaryButton(title: "Finish visit", minHeight: ReonicTheme.Metrics.minTouchTarget + 4) {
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
        }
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
                minHeight: ReonicTheme.Metrics.minButtonHeight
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
