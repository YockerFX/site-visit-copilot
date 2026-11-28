import SwiftUI

struct ObjectDetailView: View {
    @Bindable var viewModel: ObjectDetailViewModel
    let onStartAudit: () -> Void
    var onOpenVoiceCopilot: (() -> Void)? = nil

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                headerAndJobSection
                objectDescriptionSection
                collectedDataSection
                checklistReadinessSection
            }
            .padding(.horizontal, 16)
            .padding(.top, 12)
            .padding(.bottom, 28)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationTitle("Object Detail")
        .navigationBarTitleDisplayMode(.inline)
        .safeAreaInset(edge: .bottom) {
            stickyBottomBar
        }
        .task {
            await viewModel.load()
        }
    }

    private var headerAndJobSection: some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.accentIndigo) {
            VStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .top) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(viewModel.visit.streetAddress)
                            .font(.title2.weight(.bold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        Text(viewModel.visit.fullAddressLine)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                    Spacer()
                    StatusBadge.forVisitStatus(viewModel.visit.status)
                }

                JobTypeTagRow(jobTypes: viewModel.brief?.jobTypes ?? viewModel.visit.jobTypes)

                Divider()

                VStack(alignment: .leading, spacing: 4) {
                    Text("JOB DESCRIPTION")
                        .font(.caption.weight(.bold))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    Text(viewModel.brief?.jobDescription ?? viewModel.visit.jobDescription)
                        .font(.body)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                }
            }
        }
    }

    private var objectDescriptionSection: some View {
        ReonicAccentCard {
            VStack(alignment: .leading, spacing: 10) {
                Label("Object Description", systemImage: "building.2.fill")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                if let brief = viewModel.brief,
                   brief.buildingType != nil || brief.constructionYear != nil || brief.objectSummary != nil {
                    if brief.buildingType != nil || brief.constructionYear != nil || brief.eraLabel != nil {
                        HStack(spacing: 12) {
                            if let building = brief.buildingType {
                                infoPill(icon: "house.fill", text: building.displayName)
                            }
                            if let year = brief.constructionYear {
                                infoPill(icon: "calendar", text: "Built \(year)")
                            } else if let era = brief.eraLabel {
                                infoPill(icon: "calendar", text: era)
                            }
                        }
                    }

                    if let summary = brief.objectSummary, !summary.isEmpty {
                        Text(summary)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    }
                } else {
                    HStack(alignment: .top, spacing: 10) {
                        Image(systemName: "info.circle.fill")
                            .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                        Text("Building details not recorded yet. Collect them during the house audit.")
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }
            }
        }
    }

    @ViewBuilder
    private var collectedDataSection: some View {
        if let brief = viewModel.brief, brief.hasCollectedData {
            VStack(alignment: .leading, spacing: 12) {
                if !brief.priorRiskHints.isEmpty {
                    ReonicAccentCard(accentColor: ReonicTheme.Colors.warning) {
                        VStack(alignment: .leading, spacing: 12) {
                            Label("Prior Watch-Outs", systemImage: "exclamationmark.triangle.fill")
                                .font(.headline)
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)

                            ForEach(brief.priorRiskHints) { hint in
                                VStack(alignment: .leading, spacing: 6) {
                                    HStack(spacing: 8) {
                                        StatusBadge.forSeverity(hint.severity)
                                        if let norm = hint.normReference {
                                            Text(norm)
                                                .font(.caption.weight(.bold))
                                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                        }
                                        if let cost = hint.costDeltaLabel {
                                            Text(cost)
                                                .font(.caption.weight(.bold))
                                                .foregroundStyle(ReonicTheme.Colors.warning)
                                        }
                                    }
                                    Text(hint.title)
                                        .font(.subheadline.weight(.semibold))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    Text(hint.detail)
                                        .font(.footnote)
                                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                }
                                .padding(10)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .background(ReonicTheme.Colors.canvas)
                                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                            }
                        }
                    }
                }

                if !brief.collectedNotes.isEmpty {
                    ReonicAccentCard {
                        VStack(alignment: .leading, spacing: 8) {
                            Label("Collected Notes", systemImage: "note.text")
                                .font(.headline)
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)

                            ForEach(brief.collectedNotes, id: \.self) { note in
                                HStack(alignment: .top, spacing: 8) {
                                    Text("•")
                                        .font(.body.weight(.bold))
                                        .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                                    Text(note)
                                        .font(.subheadline)
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                }
                            }
                        }
                    }
                }
            }
        } else {
            ReonicAccentCard(accentColor: ReonicTheme.Colors.primaryBlue, backgroundColor: ReonicTheme.Colors.card) {
                VStack(alignment: .leading, spacing: 6) {
                    Label("First Technical Visit", systemImage: "sparkles")
                        .font(.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Text("No prior site data collected yet. Only the job type is known.")
                        .font(.subheadline)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
            }
        }
    }

    private var checklistReadinessSection: some View {
        ReonicAccentCard(
            accentColor: viewModel.checklist != nil ? ReonicTheme.Colors.success : ReonicTheme.Colors.primaryBlue
        ) {
            VStack(alignment: .leading, spacing: 10) {
                Label("Visit Checklist", systemImage: "checklist")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                if viewModel.isLoadingChecklist {
                    HStack(spacing: 10) {
                        ProgressView()
                        let jobLabel = viewModel.visit.jobTypes.map(\.displayName).joined(separator: " + ")
                        Text("Loading checklist for \(jobLabel)...")
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                } else if let checklist = viewModel.checklist {
                    Text(checklist.templateName)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)

                    let photoCount = checklist.allSlots.filter { $0.kind == .photo }.count
                    Text("\(photoCount) photo slots • \(checklist.zones.count) zones • \(checklist.completedRequiredCount)/\(checklist.totalRequiredCount) required done")
                        .font(.footnote)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)

                    StatusBadge(
                        title: "Saved on device for full visit",
                        systemImage: "checkmark.shield.fill",
                        foreground: ReonicTheme.Colors.success,
                        background: ReonicTheme.Colors.successTint
                    )
                } else if let error = viewModel.errorMessage {
                    Text(error)
                        .font(.footnote)
                        .foregroundStyle(ReonicTheme.Colors.danger)
                    ReonicSecondaryButton(title: "Retry Loading Checklist", systemImage: "arrow.clockwise") {
                        Task { await viewModel.retryChecklistLoad() }
                    }
                }
            }
        }
    }

    private var stickyBottomBar: some View {
        VStack(spacing: 0) {
            Divider()
            HStack(spacing: 10) {
                ReonicPrimaryButton(
                    title: viewModel.primaryButtonTitle,
                    systemImage: "camera.viewfinder",
                    minHeight: ReonicTheme.Metrics.primaryCTAHeight,
                    isLoading: viewModel.isLoadingChecklist,
                    isDisabled: !viewModel.canStartAudit,
                    action: onStartAudit
                )
                if let onOpenVoiceCopilot {
                    Button(action: onOpenVoiceCopilot) {
                        VStack(spacing: 4) {
                            Image(systemName: "waveform.circle.fill")
                                .font(.title3)
                            Text("Voice AI")
                                .font(.caption.weight(.bold))
                        }
                        .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                        .frame(width: 82, height: ReonicTheme.Metrics.primaryCTAHeight)
                        .background(
                            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                                .fill(ReonicTheme.DomainColors.electricalTint)
                        )
                        .overlay(
                            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                                .stroke(ReonicTheme.Colors.primaryBlue.opacity(0.35), lineWidth: 1)
                        )
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 12)
            .padding(.bottom, 12)
        }
        .background(ReonicTheme.Colors.card)
    }

    private func infoPill(icon: String, text: String) -> some View {
        HStack(spacing: 5) {
            Image(systemName: icon)
                .font(.caption)
            Text(text)
                .font(.caption.weight(.semibold))
        }
        .foregroundStyle(ReonicTheme.Colors.textPrimary)
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
        .background(Capsule().fill(ReonicTheme.Colors.neutralTint))
    }
}
