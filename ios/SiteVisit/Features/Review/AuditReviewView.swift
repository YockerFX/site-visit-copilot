import SwiftUI

struct AuditReviewView: View {
    @Bindable var viewModel: AuditReviewViewModel
    let checklist: AuditChecklist
    let photos: [CapturedPhoto]
    let audioNotes: [AudioNote]
    let draftFacts: [OnDeviceDraftFact]
    let onBackToCapture: (String?) -> Void
    let onCompleted: (Bool, String?, String?) -> Void

    private let processingSteps = [
        "Uploading photos and audio recording",
        "Running Gemini Vision & transcript extraction",
        "Checking safety rules and checklist readiness",
    ]

    var body: some View {
        Group {
            switch viewModel.phase {
            case .idle:
                submittingView(activeStep: 0)
            case .submitting(let stepIndex):
                submittingView(activeStep: stepIndex)
            case .completing:
                VStack(spacing: 12) {
                    ProgressView()
                    Text("Finalizing site visit...")
                        .font(.headline)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(ReonicTheme.Colors.canvas)
            case .passed, .actionRequired, .backendUnavailable, .submitted:
                readinessListView
            }
        }
        .navigationTitle("Readiness Check")
        .navigationBarTitleDisplayMode(.inline)
        .sheet(isPresented: $viewModel.isShowingForcePassSheet) {
            ForcePassSheetView(viewModel: viewModel) {
                Task {
                    let ok = await viewModel.confirmForcePass()
                    if ok {
                        onCompleted(
                            true,
                            viewModel.selectedForcePassReason.label,
                            viewModel.forcePassNote.trimmingCharacters(in: .whitespacesAndNewlines)
                        )
                    }
                }
            }
        }
        .task {
            if viewModel.phase == .idle {
                await viewModel.runSubmission(
                    checklist: checklist,
                    photos: photos,
                    audioNotes: audioNotes,
                    draftFacts: draftFacts
                )
            }
        }
    }

    // MARK: - Processing State

    private func submittingView(activeStep: Int) -> some View {
        List {
            Section {
                VStack(alignment: .leading, spacing: 14) {
                    HStack(spacing: 10) {
                        ProgressView()
                        Text("Verifying site visit on backend")
                            .font(.headline)
                    }

                    ForEach(Array(processingSteps.enumerated()), id: \.offset) { index, title in
                        HStack(spacing: 10) {
                            Image(systemName: index < activeStep ? "checkmark.circle.fill" : (index == activeStep ? "circle.dotted" : "circle"))
                                .foregroundStyle(index < activeStep ? ReonicTheme.Colors.success : ReonicTheme.Colors.primaryBlue)
                            Text(title)
                                .font(.subheadline)
                                .foregroundStyle(index <= activeStep ? ReonicTheme.Colors.textPrimary : ReonicTheme.Colors.textSecondary)
                        }
                    }
                }
                .padding(.vertical, 8)
            } footer: {
                Text("Uploading \(photos.count) photo(s) and \(audioNotes.count) recording(s) to Gemini Vision & Gradium STT.")
            }
        }
        .listStyle(.insetGrouped)
    }

    // MARK: - Readiness Report

    private var readinessListView: some View {
        List {
            if let result = viewModel.result {
                Section {
                    HStack(alignment: .top, spacing: 12) {
                        Image(systemName: summaryIcon(result.outcome))
                            .font(.title2)
                            .foregroundStyle(summaryColor(result.outcome))

                        VStack(alignment: .leading, spacing: 4) {
                            Text(summaryTitle(result.outcome))
                                .accessibilityIdentifier("review.outcome")
                                .font(.headline)
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)

                            Text(result.summaryMessage)
                                .font(.subheadline)
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        }
                    }
                    .padding(.vertical, 6)
                }

                if let errorMessage = viewModel.errorMessage {
                    Section {
                        Text(errorMessage)
                            .accessibilityIdentifier("review.error")
                            .font(.footnote)
                            .foregroundStyle(ReonicTheme.Colors.warning)
                    }
                }

                if !result.riskAndConflictIssues.isEmpty {
                    Section("Safety Hazards & Conflicts (\(result.riskAndConflictIssues.count))") {
                        ForEach(result.riskAndConflictIssues) { issue in
                            readinessIssueRow(issue)
                        }
                    }
                }

                if !result.retakeIssues.isEmpty {
                    Section("Photo Quality Retakes (\(result.retakeIssues.count))") {
                        ForEach(result.retakeIssues) { issue in
                            readinessIssueRow(issue)
                        }
                    }
                }

                if !result.missingIssues.isEmpty {
                    Section("Missing Required Items (\(result.missingIssues.count))") {
                        ForEach(result.missingIssues) { issue in
                            readinessIssueRow(issue)
                        }
                    }
                }
            }
        }
        .listStyle(.insetGrouped)
        .safeAreaInset(edge: .bottom) {
            bottomActions
        }
    }

    private func readinessIssueRow(_ issue: VerificationIssue) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: issue.severity.systemImage)
                    .font(.body)
                    .foregroundStyle(severityColor(issue.severity))
                    .padding(.top, 2)

                VStack(alignment: .leading, spacing: 3) {
                    Text(issue.title)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Text(issue.instruction)
                        .font(.footnote)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    if let category = ReonicCategory.infer(from: "\(issue.title) \(issue.instruction)") {
                        ReonicCategoryBadge(category)
                            .padding(.top, 2)
                    }
                }
            }

            HStack(spacing: 10) {
                if issue.kind == .retakePhoto || issue.kind == .missingItem {
                    Button {
                        onBackToCapture(issue.slotId)
                    } label: {
                        Label(issue.kind == .retakePhoto ? "Retake" : "Capture", systemImage: "camera")
                            .font(.footnote.weight(.semibold))
                    }
                    .buttonStyle(.borderedProminent)
                    .controlSize(.small)
                    .tint(ReonicTheme.Colors.primaryBlue)
                    .accessibilityIdentifier("review.issue.\(issue.id).action")
                }

                Button("Confirm on Site") {
                    viewModel.resolveIssueLocally(issueId: issue.id)
                }
                .font(.footnote.weight(.medium))
                .buttonStyle(.bordered)
                .controlSize(.small)
                .accessibilityIdentifier("review.issue.\(issue.id).resolve")
            }
        }
        .padding(.vertical, 4)
    }

    private var bottomActions: some View {
        VStack(spacing: 8) {
            if viewModel.phase == .passed {
                ReonicPrimaryButton(
                    title: "Submit Visit to Office",
                    systemImage: "paperplane.fill",
                    tint: ReonicTheme.Colors.success
                ) {
                    Task {
                        let ok = await viewModel.confirmStandardFinish()
                        if ok { onCompleted(false, nil, nil) }
                    }
                }
                .accessibilityIdentifier("review.submit")
            } else if viewModel.phase == .backendUnavailable {
                ReonicPrimaryButton(title: "Retry Verification", systemImage: "arrow.clockwise") {
                    Task {
                        await viewModel.runSubmission(
                            checklist: checklist,
                            photos: photos,
                            audioNotes: audioNotes,
                            draftFacts: draftFacts
                        )
                    }
                }
                .accessibilityIdentifier("review.retry")
                ReonicSecondaryButton(title: "Submit with Field Exception", systemImage: "checkmark.shield") {
                    viewModel.isShowingForcePassSheet = true
                }
                .accessibilityIdentifier("review.finishAnyway")
            } else {
                ReonicPrimaryButton(title: "Back to Checklist & Camera", systemImage: "camera.fill") {
                    onBackToCapture(viewModel.result?.unresolvedIssues.first?.slotId)
                }
                .accessibilityIdentifier("review.backToCapture")
                Button("Submit with Field Exception...") {
                    viewModel.isShowingForcePassSheet = true
                }
                .accessibilityIdentifier("review.finishAnyway")
                .font(.subheadline.weight(.medium))
                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                .padding(.vertical, 6)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .background(.bar)
    }

    private func summaryIcon(_ outcome: VerificationOutcome) -> String {
        switch outcome {
        case .passed: return "checkmark.seal.fill"
        case .actionRequired: return "exclamationmark.triangle.fill"
        case .backendUnavailable: return "wifi.exclamationmark"
        }
    }

    private func summaryColor(_ outcome: VerificationOutcome) -> Color {
        switch outcome {
        case .passed: return ReonicTheme.Colors.success
        case .actionRequired: return ReonicTheme.Colors.warning
        case .backendUnavailable: return ReonicTheme.Colors.danger
        }
    }

    private func summaryTitle(_ outcome: VerificationOutcome) -> String {
        switch outcome {
        case .passed: return "Ready to Leave"
        case .actionRequired: return "Review Before Leaving"
        case .backendUnavailable: return "Saved Offline"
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
