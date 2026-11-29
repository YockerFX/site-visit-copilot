import SwiftUI

struct AuditReviewView: View {
    @Bindable var viewModel: AuditReviewViewModel
    let checklist: AuditChecklist
    let photos: [CapturedPhoto]
    let audioNotes: [AudioNote]
    let draftFacts: [OnDeviceDraftFact]
    let onBackToCapture: (String?) -> Void
    var onResolveConflictChoice: ((String?, String) -> Void)? = nil
    let onCompleted: (_ wasForcePassed: Bool, _ reasonLabel: String?, _ note: String?) -> Void

    private let submissionSteps = [
        "Sending photos and voice notes",
        "Checking photo clarity",
        "Checking what is still missing",
    ]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                speechMuteControlRow

                switch viewModel.phase {
                case .idle, .submitting:
                    submittingCard
                case .completing:
                    completingCard
                case .passed, .actionRequired, .backendUnavailable, .submitted:
                    if let result = viewModel.result {
                        gateSummaryBanner(result)
                        orderedIssuesList(result)
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 14)
            .padding(.bottom, 28)
        }
        .background(Color.white)
        .navigationTitle("Finish Visit")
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
                let reasonLabel = viewModel.selectedForcePassReason.label
                let note = viewModel.forcePassNote.trimmingCharacters(in: .whitespacesAndNewlines)
                Task {
                    if await viewModel.confirmForcePass() {
                        onCompleted(true, reasonLabel, note.isEmpty ? nil : note)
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

    private var speechMuteControlRow: some View {
        Button {
            viewModel.toggleSpeechMute()
        } label: {
            HStack(spacing: 10) {
                Image(systemName: viewModel.isSpeechMuted ? "speaker.slash.fill" : "speaker.wave.2.fill")
                    .font(.system(size: 20, weight: .bold))
                    .foregroundStyle(viewModel.isSpeechMuted ? ReonicTheme.Colors.textSecondary : ReonicTheme.Colors.accentIndigo)
                Text(viewModel.isSpeechMuted ? "Voice guidance: Muted" : "Voice guidance: On")
                    .font(.system(size: 18, weight: .bold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 8)
                Text(viewModel.isSpeechMuted ? "Unmute" : "Mute")
                    .font(.system(size: 18, weight: .bold))
                    .foregroundStyle(ReonicTheme.Colors.primaryBlue)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .frame(maxWidth: .infinity, minHeight: ReonicTheme.Metrics.minButtonHeight)
            .background(ReonicTheme.Colors.neutralTint)
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        }
        .buttonStyle(.plain)
        .accessibilityLabel(viewModel.isSpeechMuted ? "Unmute voice guidance" : "Mute voice guidance")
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

        return ReonicAccentCard(accentColor: ReonicTheme.Colors.primaryBlue) {
            VStack(alignment: .leading, spacing: 14) {
                HStack(spacing: 10) {
                    ProgressView()
                    Text("Checking your visit")
                        .font(.system(size: 22, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)
                }

                ForEach(Array(submissionSteps.enumerated()), id: \.offset) { index, title in
                    HStack(spacing: 10) {
                        if index < currentStep {
                            Image(systemName: "checkmark.circle.fill")
                                .foregroundStyle(ReonicTheme.Colors.success)
                        } else if index == currentStep {
                            ProgressView()
                                .scaleEffect(0.85)
                        } else {
                            Image(systemName: "circle")
                                .foregroundStyle(ReonicTheme.Colors.border)
                        }
                        Text(title)
                            .font(.system(size: 19, weight: index <= currentStep ? .bold : .medium))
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
        ReonicAccentCard(accentColor: ReonicTheme.Colors.success) {
            HStack(spacing: 12) {
                ProgressView()
                Text("Sending visit to office...")
                    .font(.system(size: 22, weight: .bold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
            }
            .padding(.vertical, 12)
        }
    }

    private func gateSummaryBanner(_ result: VerificationResult) -> some View {
        let isOffline = result.outcome == .backendUnavailable
        let openCount = viewModel.orderedIssues.count
        let isAllClear = !isOffline && openCount == 0

        let icon = isOffline ? "wifi.slash" : (isAllClear ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
        let accent = isOffline ? ReonicTheme.Colors.accentIndigo : (isAllClear ? ReonicTheme.Colors.success : ReonicTheme.Colors.warning)
        let bg = isOffline ? ReonicTheme.Colors.accentIndigoTint : (isAllClear ? ReonicTheme.Colors.successTint : ReonicTheme.Colors.warningTint)
        let headlineText = isOffline
            ? (result.summaryMessage.isEmpty ? "Offline. Photos and notes are saved on this phone." : result.summaryMessage)
            : viewModel.gateSummaryText

        return ReonicAccentCard(accentColor: accent, backgroundColor: bg) {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .top, spacing: 12) {
                    Image(systemName: icon)
                        .font(.system(size: 28, weight: .bold))
                        .foregroundStyle(accent)
                        .accessibilityHidden(true)

                    Text(headlineText)
                        .font(.system(size: 22, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)
                }

                Text("\(photos.count) photos · \(audioNotes.count) voice notes")
                    .font(.system(size: 17, weight: .semibold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary.opacity(0.8))
            }
        }
    }

    @ViewBuilder
    private func orderedIssuesList(_ result: VerificationResult) -> some View {
        let issues = viewModel.orderedIssues
        if !issues.isEmpty {
            VStack(alignment: .leading, spacing: 14) {
                ForEach(issues) { issue in
                    issueCard(issue)
                }
            }
        }
    }

    private func issueCard(_ issue: VerificationIssue) -> some View {
        let accent: Color = issue.isPlannerRequest
            ? ReonicTheme.Colors.danger
            : severityColor(issue.severity)

        return ReonicAccentCard(accentColor: accent) {
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 8) {
                    if issue.isPlannerRequest {
                        StatusBadge(
                            title: "Planner Request",
                            systemImage: "bell.badge.fill",
                            foreground: ReonicTheme.Colors.danger,
                            background: ReonicTheme.Colors.dangerTint
                        )
                    } else {
                        StatusBadge.forSeverity(issue.severity)
                    }
                    Spacer()
                }

                if issue.isPlannerRequest {
                    Text(LeaveSiteGateBuilder.plannerRequestDisplayText(prompt: issue.instruction))
                        .font(.system(size: 22, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)
                } else {
                    Text(issue.title)
                        .font(.system(size: 22, weight: .bold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)

                    Text(issue.instruction)
                        .font(.system(size: 20, weight: .semibold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)
                }

                if let detail = issue.reasonDetail, !detail.isEmpty {
                    Text(detail)
                        .font(.system(size: 17, weight: .medium))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary.opacity(0.75))
                        .fixedSize(horizontal: false, vertical: true)
                }

                if issue.kind == .conflict && !issue.choices.isEmpty {
                    VStack(spacing: 10) {
                        ForEach(issue.choices, id: \.self) { choice in
                            ReonicPrimaryButton(
                                title: choice,
                                systemImage: "checkmark.circle.fill",
                                fillColor: ReonicTheme.Colors.primaryBlue,
                                minHeight: ReonicTheme.Metrics.fieldButtonHeight
                            ) {
                                viewModel.resolveConflictChoice(issueId: issue.id, choice: choice)
                                onResolveConflictChoice?(issue.slotId, choice)
                            }
                        }
                    }
                } else {
                    ReonicPrimaryButton(
                        title: "Do it now",
                        systemImage: "camera.fill",
                        fillColor: issue.isPlannerRequest ? ReonicTheme.Colors.danger : ReonicTheme.Colors.primaryBlue,
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight
                    ) {
                        viewModel.stopSpeaking()
                        onBackToCapture(issue.slotId)
                    }
                }
            }
        }
    }

    @ViewBuilder
    private var bottomActionArea: some View {
        if let result = viewModel.result, viewModel.phase != .idle {
            VStack(spacing: 10) {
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
                        ReonicSecondaryButton(
                            title: "Leave anyway",
                            systemImage: "exclamationmark.shield",
                            minHeight: 60
                        ) {
                            viewModel.isShowingForcePassSheet = true
                        }
                    } else if result.outcome == .passed || viewModel.orderedIssues.isEmpty {
                        ReonicPrimaryButton(
                            title: "Send to office",
                            systemImage: "checkmark.circle.fill",
                            fillColor: ReonicTheme.Colors.success,
                            minHeight: ReonicTheme.Metrics.fieldButtonHeight
                        ) {
                            Task {
                                if await viewModel.confirmStandardFinish() {
                                    onCompleted(false, nil, nil)
                                }
                            }
                        }
                    } else {
                        ReonicPrimaryButton(
                            title: "Check again",
                            systemImage: "arrow.clockwise",
                            minHeight: ReonicTheme.Metrics.fieldButtonHeight
                        ) {
                            Task { await triggerSubmission() }
                        }
                        ReonicSecondaryButton(
                            title: "Leave anyway",
                            systemImage: "exclamationmark.shield",
                            minHeight: 60
                        ) {
                            viewModel.isShowingForcePassSheet = true
                        }
                    }
                }
                .padding(.horizontal, 16)
                .padding(.bottom, 12)
            }
            .background(Color.white)
        }
    }

    private func severityColor(_ severity: FlagSeverity) -> Color {
        switch severity {
        case .critical: return ReonicTheme.Colors.danger
        case .warning: return ReonicTheme.Colors.warning
        case .info: return ReonicTheme.Colors.primaryBlue
        }
    }
}
