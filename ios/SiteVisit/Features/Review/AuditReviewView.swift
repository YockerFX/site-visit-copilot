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
                }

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
                    }
                }

                ReonicSecondaryButton(title: "Cancel / Back to Capture", systemImage: "arrow.left") {
                    onBackToCapture(nil)
                }
                .accessibilityIdentifier("review.cancel")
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
            }
            .padding(.vertical, 12)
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
            title = "Offline or server unreachable. All photos and notes are safely saved on this iPhone."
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
                VStack(alignment: .leading, spacing: 4) {
                    Text(title)
                        .font(.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .accessibilityIdentifier("review.outcome")
                    Text("\(photos.count) photos • \(audioNotes.count) voice notes captured")
                        .accessibilityIdentifier("review.counts")
                        .font(.footnote.weight(.medium))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    // Without this every 401/404 looked like "offline"; show the real cause.
                    if case .backendUnavailable = viewModel.phase, let error = viewModel.errorMessage {
                        Text(error)
                            .font(.footnote.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.danger)
                            .accessibilityIdentifier("review.error")
                    }
                }
            }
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
                .accessibilityAddTraits(.isHeader)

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

                        Text(issue.title)
                            .font(.headline)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)

                        Text(issue.instruction)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)

                        if let detail = issue.reasonDetail, !detail.isEmpty {
                            Text(detail)
                                .font(.footnote)
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        }

                        VStack(spacing: 8) {
                            ReonicPrimaryButton(
                                title: primaryActionTitle,
                                systemImage: primaryIcon,
                                minHeight: ReonicTheme.Metrics.minButtonHeight
                            ) {
                                onBackToCapture(issue.slotId)
                            }
                            .accessibilityIdentifier("review.issue.\(issue.id).action")

                            if allowResolve {
                                ReonicSecondaryButton(
                                    title: "Confirm on Site — Mark Resolved",
                                    systemImage: "checkmark.circle",
                                    minHeight: ReonicTheme.Metrics.minButtonHeight
                                ) {
                                    viewModel.resolveIssueLocally(issueId: issue.id)
                                }
                                .accessibilityIdentifier("review.issue.\(issue.id).resolve")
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
                            title: "Try sending again",
                            systemImage: "arrow.clockwise"
                        ) {
                            Task { await triggerSubmission() }
                        }
                        .accessibilityIdentifier("review.retry")
                        ReonicSecondaryButton(
                            title: "Finish anyway",
                            systemImage: "checkmark.shield"
                        ) {
                            viewModel.isShowingForcePassSheet = true
                        }
                        .accessibilityIdentifier("review.finishAnyway")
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
                        .accessibilityIdentifier("review.finishSend")
                    } else {
                        ReonicPrimaryButton(
                            title: "Check again",
                            systemImage: "arrow.clockwise"
                        ) {
                            Task { await triggerSubmission() }
                        }
                        .accessibilityIdentifier("review.checkAgain")
                        ReonicSecondaryButton(
                            title: "Finish anyway",
                            systemImage: "checkmark.shield"
                        ) {
                            viewModel.isShowingForcePassSheet = true
                        }
                        .accessibilityIdentifier("review.finishAnyway")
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
