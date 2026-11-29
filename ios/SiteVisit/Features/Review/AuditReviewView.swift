import SwiftUI

struct AuditReviewView: View {
    @Bindable var viewModel: AuditReviewViewModel
    let visit: VisitSummary?
    let checklist: AuditChecklist
    let photos: [CapturedPhoto]
    let audioNotes: [AudioNote]
    let draftFacts: [OnDeviceDraftFact]
    let persistSignatureImage: (_ stepId: String, _ pngData: Data) async throws -> String
    let onSaveSignatures: ([StepSignatureRecord]) async -> Void
    let onBackToCapture: (String?) -> Void
    let onCompleted: (_ wasForcePassed: Bool, _ reasonLabel: String?, _ note: String?) -> Void

    @State private var isShowingCustomerSignOff = false
    @State private var pendingForcePass: (reasonLabel: String, note: String?)? = nil

    private let submissionSteps = [
        "Uploading photos and audio notes",
        "Checking photo clarity and framing",
        "Checking required slots and site risks",
    ]

    private var bundleSteps: [SignableBundleStep] {
        SignableBundleStep.buildSteps(from: checklist, photos: photos)
    }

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
                        signOffPreviewCard
                        issueBuckets(result)
                    }
                }
            }
            .padding(.horizontal, 18)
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
                pendingForcePass = (reasonLabel, note.isEmpty ? nil : note)
                viewModel.isShowingForcePassSheet = false
                // Route through end-of-visit Customer Bundle Sign-Off before final submission
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {
                    isShowingCustomerSignOff = true
                }
            }
        }
        .fullScreenCover(isPresented: $isShowingCustomerSignOff) {
            CustomerSignOffView(
                visitId: viewModel.visitId,
                visitTitle: visit?.streetAddress ?? viewModel.visitId,
                defaultSignerName: visit?.homeownerName ?? "Homeowner",
                steps: bundleSteps,
                persistSignatureImage: persistSignatureImage,
                onSkipSignOff: {
                    isShowingCustomerSignOff = false
                    Task { await finalizeSubmission(signatures: []) }
                },
                onCompleteBundle: { records in
                    isShowingCustomerSignOff = false
                    Task { await finalizeSubmission(signatures: records) }
                }
            )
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

    private func finalizeSubmission(signatures: [StepSignatureRecord]) async {
        if !signatures.isEmpty {
            await onSaveSignatures(signatures)
        }
        if let forcePass = pendingForcePass {
            pendingForcePass = nil
            if await viewModel.confirmForcePass() {
                onCompleted(true, forcePass.reasonLabel, forcePass.note)
            }
        } else {
            if await viewModel.confirmStandardFinish() {
                onCompleted(false, nil, nil)
            }
        }
    }

    private var submittingCard: some View {
        let currentStep: Int
        if case .submitting(let step) = viewModel.phase {
            currentStep = step
        } else {
            currentStep = 0
        }

        return ReonicAccentCard(accentColor: ReonicTheme.Colors.accentIndigo) {
            VStack(alignment: .leading, spacing: 14) {
                HStack(spacing: 10) {
                    ProgressView()
                    Text("Checking Your Site Visit")
                        .font(ReonicTheme.Typography.headline)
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
                                .foregroundStyle(ReonicTheme.Colors.checkboxBorder)
                        }
                        Text(title)
                            .font(.subheadline.weight(index <= currentStep ? .semibold : .regular))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    }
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
                Text("Sending audit & signatures to office…")
                    .font(ReonicTheme.Typography.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
            }
            .padding(.vertical, 12)
        }
    }

    private func outcomeBanner(_ result: VerificationResult) -> some View {
        let (title, icon, fg, bg, stripe): (String, String, Color, Color, Color)
        switch result.outcome {
        case .passed:
            title = "All checks passed — ready for customer sign-off"
            icon = "checkmark.seal.fill"
            fg = ReonicTheme.Colors.success
            bg = ReonicTheme.Colors.successTint
            stripe = ReonicTheme.Colors.success
        case .actionRequired:
            let count = result.unresolvedIssues.count
            title = count == 0
                ? "All items addressed — ready for customer sign-off"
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
                        .font(ReonicTheme.Typography.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Text("\(photos.count) photos · \(audioNotes.count) voice notes captured")
                        .font(.footnote.weight(.medium))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
            }
        }
    }

    /// Preview card showing the customer signature bundle steps that will be signed in landscape flip screen.
    private var signOffPreviewCard: some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.accentIndigo) {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Label("Customer Signature Bundle", systemImage: "signature")
                        .font(ReonicTheme.Typography.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Spacer()
                    ReonicChip(title: "\(bundleSteps.count) STEPS")
                }

                Text("Before closing this visit, flip the phone to landscape so the customer can sign off each completed step.")
                    .font(.footnote)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)

                VStack(alignment: .leading, spacing: 6) {
                    ForEach(bundleSteps) { step in
                        HStack(spacing: 8) {
                            Text("\(step.index).")
                                .font(.caption.weight(.bold))
                                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                                .frame(width: 18, alignment: .leading)
                            Text(step.title)
                                .font(.subheadline.weight(.medium))
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            Spacer()
                            Text(step.subtitle)
                                .font(.caption2)
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        }
                    }
                }
                .padding(10)
                .background(
                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                        .fill(ReonicTheme.Colors.fill)
                )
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
                .font(ReonicTheme.Typography.section)
                .foregroundStyle(ReonicTheme.Colors.textPrimary)

            ForEach(issues) { issue in
                ReonicAccentCard(accentColor: severityColor(issue.severity)) {
                    VStack(alignment: .leading, spacing: 10) {
                        HStack(spacing: 8) {
                            StatusBadge.forSeverity(issue.severity)
                            if issue.blocking {
                                ReonicChip(title: "REQUIRED", foreground: ReonicTheme.Colors.danger, background: ReonicTheme.Colors.dangerTint)
                            }
                            Spacer()
                        }

                        Text(issue.title)
                            .font(ReonicTheme.Typography.headline)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)

                        Text(issue.instruction)
                            .font(ReonicTheme.Typography.subhead)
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
                Divider().overlay(ReonicTheme.Colors.border)
                VStack(spacing: 10) {
                    if result.outcome == .backendUnavailable {
                        ReonicPrimaryButton(
                            title: "Retry Backend Check",
                            systemImage: "arrow.clockwise"
                        ) {
                            Task { await triggerSubmission() }
                        }
                        ReonicSecondaryButton(
                            title: "Customer Sign-Off & Queue Offline",
                            systemImage: "signature"
                        ) {
                            viewModel.isShowingForcePassSheet = true
                        }
                    } else if result.outcome == .passed || !result.hasBlockingIssues {
                        ReonicPrimaryButton(
                            title: "Customer Sign-Off & Finish",
                            systemImage: "signature",
                            fillColor: ReonicTheme.Colors.accentIndigo
                        ) {
                            pendingForcePass = nil
                            isShowingCustomerSignOff = true
                        }
                    } else {
                        ReonicPrimaryButton(
                            title: "Re-Check Visit",
                            systemImage: "arrow.clockwise"
                        ) {
                            Task { await triggerSubmission() }
                        }
                        ReonicSecondaryButton(
                            title: "Customer Sign-Off & Force Pass",
                            systemImage: "signature"
                        ) {
                            viewModel.isShowingForcePassSheet = true
                        }
                    }
                }
                .padding(.horizontal, 18)
                .padding(.bottom, 12)
            }
            .background(ReonicTheme.Colors.canvas)
        }
    }

    private func severityColor(_ severity: FlagSeverity) -> Color {
        switch severity {
        case .critical: return ReonicTheme.Colors.danger
        case .warning: return ReonicTheme.Colors.warning
        case .info: return ReonicTheme.Colors.accentIndigo
        }
    }
}
