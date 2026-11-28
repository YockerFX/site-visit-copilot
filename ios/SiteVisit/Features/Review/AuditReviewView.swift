import SwiftUI

struct AuditReviewView: View {
    @Bindable var viewModel: AuditReviewViewModel
    let checklist: AuditChecklist
    let photos: [CapturedPhoto]
    let audioNotes: [AudioNote]
    let draftFacts: [OnDeviceDraftFact]
    let onBackToCapture: (String?) -> Void
    let onCompleted: (_ wasForcePassed: Bool, _ reasonLabel: String?, _ note: String?) -> Void

    private let submissionSteps = [
        "Uploading photos and audio notes",
        "Checking photo clarity and framing",
        "Checking required slots and site risks",
    ]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                speechMuteControlRow

                switch viewModel.phase {
                case .idle, .submitting:
                    submittingCard
                case .completing:
                    completingCard
                case .passed, .actionRequired, .backendUnavailable, .submitted:
                    if let result = viewModel.result {
                        outcomeBanner(result)
                        issueBuckets(result)
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 14)
            .padding(.bottom, 28)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationTitle("Audit Verification")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar(.hidden, for: .tabBar)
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
                    .font(.title3.weight(.bold))
                    .foregroundStyle(viewModel.isSpeechMuted ? ReonicTheme.Colors.textSecondary : ReonicTheme.Colors.accentIndigo)
                Text(viewModel.isSpeechMuted ? "Spoken Follow-Up: Muted" : "Spoken Follow-Up: On")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 8)
                Text(viewModel.isSpeechMuted ? "Unmute" : "Mute")
                    .font(.subheadline.weight(.bold))
                    .foregroundStyle(ReonicTheme.Colors.primaryBlue)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .frame(maxWidth: .infinity, minHeight: ReonicTheme.Metrics.minButtonHeight)
            .background(ReonicTheme.Colors.card)
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .stroke(ReonicTheme.Colors.border, lineWidth: 1)
            )
        }
        .buttonStyle(.plain)
        .accessibilityLabel(viewModel.isSpeechMuted ? "Unmute spoken follow-ups" : "Mute spoken follow-ups")
        .accessibilityHint("Toggles automatic spoken voice guidance on the verification screen")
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
                    Text("Checking Your Site Visit")
                        .font(.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .accessibilityElement(children: .combine)

                ForEach(Array(submissionSteps.enumerated()), id: \.offset) { index, title in
                    HStack(spacing: 10) {
                        if index < currentStep {
                            Image(systemName: "checkmark.circle.fill")
                                .foregroundStyle(ReonicTheme.Colors.success)
                        } else if index == currentStep {
                            ProgressView()
                                .scaleEffect(0.8)
                        } else {
                            Image(systemName: "circle")
                                .foregroundStyle(ReonicTheme.Colors.border)
                        }
                        Text(title)
                            .font(.subheadline.weight(index <= currentStep ? .semibold : .regular))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .lineLimit(nil)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    .accessibilityElement(children: .combine)
                }

                ReonicSecondaryButton(title: "Cancel / Back to Capture", systemImage: "arrow.left") {
                    onBackToCapture(nil)
                }
            }
        }
    }

    private var completingCard: some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.success) {
            HStack(spacing: 12) {
                ProgressView()
                Text("Sending audit to office...")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(nil)
            }
            .padding(.vertical, 12)
            .accessibilityElement(children: .combine)
        }
    }

    private func outcomeBanner(_ result: VerificationResult) -> some View {
        let (title, icon, fg, bg, stripe): (String, String, Color, Color, Color)
        switch result.outcome {
        case .passed:
            title = "All checks passed — ready to send to office"
            icon = "checkmark.seal.fill"
            fg = ReonicTheme.Colors.success
            bg = ReonicTheme.Colors.successTint
            stripe = ReonicTheme.Colors.success
        case .actionRequired:
            let count = result.unresolvedIssues.count
            title = count == 0
                ? "All items addressed — ready to send"
                : "\(count) items need attention before leaving"
            icon = count == 0 ? "checkmark.circle.fill" : "exclamationmark.triangle.fill"
            fg = count == 0 ? ReonicTheme.Colors.success : ReonicTheme.Colors.warning
            bg = count == 0 ? ReonicTheme.Colors.successTint : ReonicTheme.Colors.warningTint
            stripe = fg
        case .backendUnavailable:
            title = result.summaryMessage.isEmpty
                ? "Offline or server unreachable. All photos and notes are safely saved on this iPhone."
                : result.summaryMessage
            icon = "wifi.slash"
            fg = ReonicTheme.Colors.accentIndigo
            bg = ReonicTheme.Colors.accentIndigoTint
            stripe = ReonicTheme.Colors.accentIndigo
        }

        return ReonicAccentCard(accentColor: stripe, backgroundColor: bg) {
            HStack(alignment: .top, spacing: 12) {
                Image(systemName: icon)
                    .font(.title2.weight(.bold))
                    .foregroundStyle(fg)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 4) {
                    Text(title)
                        .font(.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)
                    Text("\(photos.count) photos • \(audioNotes.count) voice notes captured")
                        .font(.footnote.weight(.medium))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .accessibilityElement(children: .combine)
        }
    }

    @ViewBuilder
    private func issueBuckets(_ result: VerificationResult) -> some View {
        if !result.retakeIssues.isEmpty {
            issueSection(
                header: "Photos to Retake",
                issues: result.retakeIssues,
                primaryActionTitle: "Retake Photo",
                primaryIcon: "camera.rotate.fill",
                allowResolve: false
            )
        }

        if !result.missingIssues.isEmpty {
            issueSection(
                header: "Missing Photos and Details",
                issues: result.missingIssues,
                primaryActionTitle: "Capture Now",
                primaryIcon: "camera.fill",
                allowResolve: false
            )
        }

        if !result.riskAndConflictIssues.isEmpty {
            issueSection(
                header: "Risk Flags and Conflicts",
                issues: result.riskAndConflictIssues,
                primaryActionTitle: "Add Detail Photo",
                primaryIcon: "plus.viewfinder",
                allowResolve: true
            )
        }
    }

    private func issueSection(
        header: String,
        issues: [VerificationIssue],
        primaryActionTitle: String,
        primaryIcon: String,
        allowResolve: Bool
    ) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(header)
                .font(.title3.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .lineLimit(nil)
                .fixedSize(horizontal: false, vertical: true)

            ForEach(issues) { issue in
                ReonicAccentCard(accentColor: severityColor(issue.severity)) {
                    VStack(alignment: .leading, spacing: 10) {
                        HStack(spacing: 8) {
                            StatusBadge.forSeverity(issue.severity)
                            if issue.blocking {
                                Text("REQUIRED")
                                    .font(.caption2.weight(.bold))
                                    .foregroundStyle(ReonicTheme.Colors.danger)
                            }
                            Spacer()
                        }
                        .accessibilityElement(children: .combine)

                        Text(issue.title)
                            .font(.headline)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .lineLimit(nil)
                            .fixedSize(horizontal: false, vertical: true)

                        Text(issue.instruction)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .lineLimit(nil)
                            .fixedSize(horizontal: false, vertical: true)

                        if let detail = issue.reasonDetail, !detail.isEmpty {
                            Text(detail)
                                .font(.footnote)
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                .lineLimit(nil)
                                .fixedSize(horizontal: false, vertical: true)
                        }

                        VStack(spacing: 8) {
                            ReonicPrimaryButton(
                                title: primaryActionTitle,
                                systemImage: primaryIcon,
                                minHeight: ReonicTheme.Metrics.minButtonHeight
                            ) {
                                onBackToCapture(issue.slotId)
                            }

                            if allowResolve {
                                ReonicSecondaryButton(
                                    title: "Confirm on Site — Mark Resolved",
                                    systemImage: "checkmark.circle",
                                    minHeight: ReonicTheme.Metrics.minButtonHeight
                                ) {
                                    viewModel.resolveIssueLocally(issueId: issue.id)
                                }
                            }
                        }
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
                            title: "Retry Backend Check",
                            systemImage: "arrow.clockwise"
                        ) {
                            Task { await triggerSubmission() }
                        }
                        ReonicSecondaryButton(
                            title: "Force Pass & Queue Offline",
                            systemImage: "checkmark.shield"
                        ) {
                            viewModel.isShowingForcePassSheet = true
                        }
                    } else if result.outcome == .passed || !result.hasBlockingIssues {
                        ReonicPrimaryButton(
                            title: "Finish & Send Audit",
                            systemImage: "checkmark.circle.fill",
                            fillColor: ReonicTheme.Colors.success
                        ) {
                            Task {
                                if await viewModel.confirmStandardFinish() {
                                    onCompleted(false, nil, nil)
                                }
                            }
                        }
                    } else {
                        ReonicPrimaryButton(
                            title: "Re-Check Visit",
                            systemImage: "arrow.clockwise"
                        ) {
                            Task { await triggerSubmission() }
                        }
                        ReonicSecondaryButton(
                            title: "Everything Is in Place — Force Pass",
                            systemImage: "checkmark.shield"
                        ) {
                            viewModel.isShowingForcePassSheet = true
                        }
                    }
                }
                .padding(.horizontal, 16)
                .padding(.bottom, 12)
            }
            .background(ReonicTheme.Colors.card)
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
