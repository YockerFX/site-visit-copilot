import SwiftUI

struct ObjectDetailView: View {
    @Bindable var viewModel: ObjectDetailViewModel
    let onStartAudit: () -> Void
    var onOpenVoiceCopilot: (() -> Void)? = nil
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                topCircularNavBar
                editorialHeaderSection
                objectDescriptionSection
                collectedDataSection
                checklistReadinessSection
            }
            .padding(.horizontal, 18)
            .padding(.top, 10)
            .padding(.bottom, 32)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationBarBackButtonHidden(true)
        .toolbar(.hidden, for: .navigationBar)
        .toolbar(.hidden, for: .tabBar)
        .safeAreaInset(edge: .bottom) {
            stickyBottomBar
        }
        .task {
            await viewModel.load()
        }
    }

    // Dribbble right-screen style circular tinted top buttons
    private var topCircularNavBar: some View {
        HStack {
            Button {
                dismiss()
            } label: {
                Image(systemName: "chevron.left")
                    .font(.subheadline.weight(.bold))
                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                    .frame(width: 42, height: 42)
                    .background(Circle().fill(ReonicTheme.Colors.accentIndigoTint))
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Back")

            Spacer()

            StatusBadge.forVisitStatus(viewModel.visit.status)

            if let onOpenVoiceCopilot {
                Button(action: onOpenVoiceCopilot) {
                    Image(systemName: "waveform")
                        .font(.subheadline.weight(.bold))
                        .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                        .frame(width: 42, height: 42)
                        .background(Circle().fill(ReonicTheme.Colors.accentIndigoTint))
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Voice Assistant")
            }
        }
    }

    // Editorial title + category folder chip (Dribbble right-screen + Reonic typography)
    private var editorialHeaderSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(metadataTimestamp)
                .font(.caption.weight(.medium))
                .foregroundStyle(ReonicTheme.Colors.textSecondary)

            Text(viewModel.visit.streetAddress)
                .font(ReonicTheme.Typography.largeTitle)
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)

            HStack(spacing: 8) {
                HStack(spacing: 6) {
                    Image(systemName: "folder.fill")
                        .font(.caption.weight(.semibold))
                    Text(viewModel.visit.homeownerName ?? viewModel.visit.fullAddressLine)
                        .font(.caption.weight(.semibold))
                }
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                .padding(.horizontal, 12)
                .padding(.vertical, 6)
                .background(
                    RoundedRectangle(cornerRadius: 8, style: .continuous)
                        .fill(ReonicTheme.Colors.accentIndigoTint)
                )

                Text(viewModel.visit.fullAddressLine)
                    .font(.caption.weight(.medium))
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }

            JobTypeTagRow(jobTypes: viewModel.brief?.jobTypes ?? viewModel.visit.jobTypes)

            Text(viewModel.brief?.jobDescription ?? viewModel.visit.jobDescription)
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .padding(.top, 4)
        }
    }

    private var metadataTimestamp: String {
        let window = viewModel.visit.scheduledWindow ?? "Today"
        return "Site Visit · \(window)"
    }

    private var objectDescriptionSection: some View {
        ReonicAccentCard {
            VStack(alignment: .leading, spacing: 10) {
                Label("Object Details", systemImage: "building.2")
                    .font(ReonicTheme.Typography.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                if let brief = viewModel.brief,
                   brief.buildingType != nil || brief.constructionYear != nil || brief.objectSummary != nil {
                    if brief.buildingType != nil || brief.constructionYear != nil || brief.eraLabel != nil {
                        HStack(spacing: 10) {
                            if let building = brief.buildingType {
                                infoPill(icon: "house", text: building.displayName)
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
                            .font(ReonicTheme.Typography.subhead)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                } else {
                    HStack(alignment: .top, spacing: 10) {
                        Image(systemName: "info.circle")
                            .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                        Text("Building details not recorded yet. Collect them during the house audit.")
                            .font(ReonicTheme.Typography.subhead)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }
            }
        }
    }

    @ViewBuilder
    private var collectedDataSection: some View {
        if let brief = viewModel.brief, brief.hasCollectedData {
            VStack(alignment: .leading, spacing: 14) {
                if !brief.priorRiskHints.isEmpty {
                    ReonicAccentCard(accentColor: ReonicTheme.Colors.warning) {
                        VStack(alignment: .leading, spacing: 12) {
                            Label("Prior Watch-Outs", systemImage: "exclamationmark.triangle.fill")
                                .font(ReonicTheme.Typography.headline)
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)

                            ForEach(brief.priorRiskHints) { hint in
                                VStack(alignment: .leading, spacing: 6) {
                                    HStack(spacing: 8) {
                                        StatusBadge.forSeverity(hint.severity)
                                        if let norm = hint.normReference {
                                            Text(norm)
                                                .font(.caption.weight(.semibold))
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
                                .padding(12)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .background(
                                    RoundedRectangle(cornerRadius: 12, style: .continuous)
                                        .fill(ReonicTheme.Colors.fill)
                                )
                            }
                        }
                    }
                }

                if !brief.collectedNotes.isEmpty {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Notes")
                            .font(ReonicTheme.Typography.section)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)

                        ForEach(brief.collectedNotes, id: \.self) { note in
                            HStack(alignment: .bottom, spacing: 10) {
                                Text(note)
                                    .font(ReonicTheme.Typography.subhead)
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    .frame(maxWidth: .infinity, alignment: .leading)
                                Text("UW")
                                    .font(.caption2.weight(.bold))
                                    .foregroundStyle(.white)
                                    .frame(width: 26, height: 26)
                                    .background(Circle().fill(ReonicTheme.Colors.accentIndigo))
                            }
                            .padding(14)
                            .background(
                                RoundedRectangle(cornerRadius: 14, style: .continuous)
                                    .fill(ReonicTheme.Colors.fill)
                            )
                        }
                    }
                }
            }
        } else {
            ReonicAccentCard(accentColor: ReonicTheme.Colors.accentIndigo) {
                VStack(alignment: .leading, spacing: 6) {
                    Label("First Technical Visit", systemImage: "sparkles")
                        .font(ReonicTheme.Typography.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Text("No prior site data collected yet. Only the job type is known.")
                        .font(ReonicTheme.Typography.subhead)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
            }
        }
    }

    private var checklistReadinessSection: some View {
        ReonicAccentCard(
            accentColor: viewModel.checklist != nil ? ReonicTheme.Colors.success : ReonicTheme.Colors.accentIndigo
        ) {
            VStack(alignment: .leading, spacing: 10) {
                Label("Visit Checklist", systemImage: "checklist")
                    .font(ReonicTheme.Typography.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                if viewModel.isLoadingChecklist {
                    HStack(spacing: 10) {
                        ProgressView()
                        let jobLabel = viewModel.visit.jobTypes.map(\.displayName).joined(separator: " + ")
                        Text("Loading checklist for \(jobLabel)…")
                            .font(ReonicTheme.Typography.subhead)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                } else if let checklist = viewModel.checklist {
                    Text(checklist.templateName)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)

                    let photoCount = checklist.allSlots.filter { $0.kind == .photo }.count
                    Text("\(photoCount) photo slots · \(checklist.zones.count) zones · \(checklist.completedRequiredCount)/\(checklist.totalRequiredCount) required done")
                        .font(.footnote)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)

                    StatusBadge(
                        title: "Saved offline for full visit",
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
            Divider().overlay(ReonicTheme.Colors.border)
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
                        Image(systemName: "waveform")
                            .font(.title3.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                            .frame(width: ReonicTheme.Metrics.primaryCTAHeight, height: ReonicTheme.Metrics.primaryCTAHeight)
                            .background(Circle().fill(ReonicTheme.Colors.accentIndigoTint))
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Open Voice Assistant")
                }
            }
            .padding(.horizontal, 18)
            .padding(.top, 12)
            .padding(.bottom, 12)
        }
        .background(ReonicTheme.Colors.canvas)
    }

    private func infoPill(icon: String, text: String) -> some View {
        HStack(spacing: 6) {
            Image(systemName: icon)
                .font(.caption)
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
            Text(text)
                .font(.caption.weight(.semibold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
        .background(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.chipCornerRadius, style: .continuous)
                .fill(ReonicTheme.Colors.fill)
        )
    }
}
