import SwiftUI

struct AuditReviewView: View {
    @Bindable var viewModel: AuditReviewViewModel
    let checklist: AuditChecklist
    let photos: [CapturedPhoto]
    let audioNotes: [AudioNote]
    let draftFacts: [OnDeviceDraftFact]
    let onBackToCapture: (String?) -> Void
    var onResolveConflictChoice: ((String?, String) -> Void)? = nil
    let onCompleted: (_ wasForcePassed: Bool, _ reasonLabel: String?, _ note: String?, _ openItemCount: Int) -> Void

    private let submissionSteps = [
        "Sending photos and voice notes",
        "Checking photo clarity",
        "Checking what is still missing",
    ]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                switch viewModel.phase {
                case .idle, .submitting:
                    submittingCard
                case .completing:
                    completingCard
                case .passed, .actionRequired, .backendUnavailable, .submitted:
                    if let result = viewModel.result {
                        gateHeader(result)
                        gateItemList
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.top, 16)
            .padding(.bottom, 32)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationTitle("Finish visit")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar(.hidden, for: .tabBar)
        .simultaneousGesture(
            TapGesture().onEnded {
                viewModel.stopSpeaking()
            }
        )
        .safeAreaInset(edge: .bottom) {
            bottomActionArea
        }
        .sheet(isPresented: $viewModel.isShowingForcePassSheet) {
            ForcePassSheetView(viewModel: viewModel) {
                let reasonLabel = viewModel.selectedForcePassReason?.label
                let note = viewModel.forcePassNote.trimmingCharacters(in: .whitespacesAndNewlines)
                let openCount = viewModel.orderedIssues.count
                Task {
                    if await viewModel.confirmForcePass() {
                        onCompleted(true, reasonLabel, note.isEmpty ? nil : note, openCount)
                    }
                }
            }
        }
        .task {
            if viewModel.phase == .idle {
                await triggerSubmission()
            }
        }
        .onDisappear {
            viewModel.stopSpeaking()
        }
    }

    private var gateItems: [GateItem] {
        GateItemBuilder.items(from: viewModel.result?.issues ?? [])
    }

    private func triggerSubmission() async {
        await viewModel.runSubmission(
            checklist: checklist,
            photos: photos,
            audioNotes: audioNotes,
            draftFacts: draftFacts
        )
    }

    private var submittingCard: some View {
        let currentStep: Int
        if case .submitting(let step) = viewModel.phase {
            currentStep = step
        } else {
            currentStep = 0
        }

        return ReonicCard {
            VStack(alignment: .leading, spacing: 14) {
                HStack(spacing: 10) {
                    ProgressView()
                    Text("Checking your visit")
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)
                }

                ForEach(Array(submissionSteps.enumerated()), id: \.offset) { index, title in
                    HStack(spacing: 10) {
                        if index < currentStep {
                            Image(systemName: "checkmark.circle.fill")
                                .foregroundStyle(ReonicTheme.Colors.success)
                                .accessibilityLabel("Done")
                        } else if index == currentStep {
                            ProgressView()
                                .scaleEffect(0.85)
                                .accessibilityLabel("In progress")
                        } else {
                            Image(systemName: "circle")
                                .foregroundStyle(ReonicTheme.Colors.ring)
                                .accessibilityLabel("Waiting")
                        }
                        Text(title)
                            .font(index <= currentStep ? ReonicTheme.Typography.bodyStrong : ReonicTheme.Typography.body)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }

                ReonicSecondaryButton(title: "Back to steps", systemImage: "arrow.left") {
                    onBackToCapture(nil)
                }
            }
        }
    }

    private var completingCard: some View {
        ReonicCard {
            HStack(spacing: 12) {
                ProgressView()
                Text("Sending visit to the office")
                    .font(ReonicTheme.Typography.title)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.vertical, 8)
        }
    }

    // MARK: - Header

    private func gateHeader(_ result: VerificationResult) -> some View {
        let isOffline = result.outcome == .backendUnavailable
        let items = gateItems
        let summary: String
        let icon: String
        let iconColor: Color
        if isOffline {
            summary = result.summaryMessage.isEmpty
                ? "Offline. Photos and notes are saved on this phone."
                : result.summaryMessage
            icon = "wifi.slash"
            iconColor = ReonicTheme.Colors.warning
        } else if items.isEmpty {
            summary = "Everything is complete. Ready to send."
            icon = "checkmark.circle.fill"
            iconColor = ReonicTheme.Colors.success
        } else {
            summary = GateItemBuilder.summaryLine(for: items)
            icon = "exclamationmark.triangle.fill"
            iconColor = ReonicTheme.Colors.warning
        }

        return VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .center) {
                Text(items.isEmpty && !isOffline ? "Ready to finish" : "Before you leave")
                    .reonicHeadline()
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 8)
                voiceButton
            }

            HStack(alignment: .top, spacing: 8) {
                Image(systemName: icon)
                    .font(.body.weight(.semibold))
                    .foregroundStyle(iconColor)
                    .accessibilityHidden(true)
                Text(summary)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textBody)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .contain)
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
        .buttonStyle(.plain)
        .accessibilityLabel(viewModel.isSpeechMuted ? "Unmute voice guidance" : "Mute voice guidance")
    }

    // MARK: - Rows

    @ViewBuilder
    private var gateItemList: some View {
        let items = gateItems
        if !items.isEmpty {
            ReonicCard(padding: 0) {
                VStack(spacing: 0) {
                    ForEach(Array(items.enumerated()), id: \.element.id) { index, item in
                        if index > 0 {
                            Divider().padding(.leading, 56)
                        }
                        gateRow(item)
                    }
                }
            }
        }
    }

    private func iconColor(for tone: GateItemTone) -> Color {
        switch tone {
        case .required: return ReonicTheme.Colors.danger
        case .check: return ReonicTheme.Colors.warning
        case .request: return ReonicTheme.Colors.textSecondary
        }
    }

    @ViewBuilder
    private func gateRow(_ item: GateItem) -> some View {
        if item.isConflict {
            // A conflict needs a decision, not a retake, so the choices stay as buttons.
            VStack(alignment: .leading, spacing: 12) {
                gateRowContent(item, showsChevron: false)
                VStack(spacing: 8) {
                    ForEach(item.choices, id: \.self) { choice in
                        ReonicSecondaryButton(title: choice) {
                            viewModel.resolveConflictChoice(issueId: item.id, choice: choice)
                            onResolveConflictChoice?(item.slotId, choice)
                        }
                    }
                }
                .padding(.leading, 44)
            }
            .padding(16)
            .accessibilityElement(children: .contain)
        } else {
            Button {
                viewModel.stopSpeaking()
                onBackToCapture(item.slotId)
            } label: {
                gateRowContent(item, showsChevron: true)
                    .padding(16)
                    .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityElement(children: .combine)
            .accessibilityHint("Opens this step")
        }
    }

    private func gateRowContent(_ item: GateItem, showsChevron: Bool) -> some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: item.systemImage)
                .font(.title3)
                .foregroundStyle(iconColor(for: item.tone))
                .frame(width: 28)
                .accessibilityHidden(true)

            VStack(alignment: .leading, spacing: 4) {
                Text(item.title)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)

                // The status word stays in the text so colour is never the only signal.
                Text(item.reason.isEmpty ? item.statusWord : item.reason)
                    .font(ReonicTheme.Typography.caption)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)
            }

            Spacer(minLength: 8)

            if showsChevron {
                Image(systemName: "chevron.right")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.ring)
                    .padding(.top, 4)
                    .accessibilityHidden(true)
            }
        }
    }

    // MARK: - Bottom action

    @ViewBuilder
    private var bottomActionArea: some View {
        if let result = viewModel.result, viewModel.phase != .idle {
            let items = gateItems
            VStack(spacing: 0) {
                Divider()
                VStack(spacing: 10) {
                    if result.outcome == .backendUnavailable {
                        ReonicPrimaryButton(
                            title: "Try again",
                            systemImage: "arrow.clockwise",
                            minHeight: ReonicTheme.Metrics.fieldButtonHeight
                        ) {
                            Task { await triggerSubmission() }
                        }
                        ReonicSecondaryButton(title: "Leave anyway", minHeight: ReonicTheme.Metrics.minButtonHeight) {
                            viewModel.isShowingForcePassSheet = true
                        }
                    } else {
                        switch GateItemBuilder.bottomAction(itemCount: result.outcome == .passed ? 0 : items.count) {
                        case .finishVisit:
                            ReonicPrimaryButton(
                                title: "Finish visit",
                                minHeight: ReonicTheme.Metrics.fieldButtonHeight
                            ) {
                                Task {
                                    if await viewModel.confirmStandardFinish() {
                                        onCompleted(false, nil, nil, 0)
                                    }
                                }
                            }
                        case .doFirstItem:
                            ReonicPrimaryButton(
                                title: "Fix next item",
                                minHeight: ReonicTheme.Metrics.fieldButtonHeight
                            ) {
                                viewModel.stopSpeaking()
                                onBackToCapture(items.first?.slotId)
                            }
                            ReonicSecondaryButton(title: "Leave anyway", minHeight: ReonicTheme.Metrics.minButtonHeight) {
                                viewModel.isShowingForcePassSheet = true
                            }
                        }
                    }
                }
                .padding(.horizontal, 20)
                .padding(.top, 12)
                .padding(.bottom, 8)
            }
            .background(ReonicTheme.Colors.canvas)
        }
    }
}
