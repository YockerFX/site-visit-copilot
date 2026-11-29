import SwiftUI

struct ObjectDetailView: View {
    @Bindable var viewModel: ObjectDetailViewModel
    let onStartAudit: () -> Void

    @State private var showsDetails = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xl) {
                if let storageWarning = viewModel.lowStorageWarning {
                    storageWarningCard(message: storageWarning)
                }
                headerSection
                watchOutsSection
                detailsSection
                checklistErrorSection
            }
            .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
            .padding(.top, ReonicTheme.Spacing.xs)
            .padding(.bottom, ReonicTheme.Spacing.xxl)
        }
        .background(ReonicTheme.Colors.canvas)
        // The address below is the screen title; the inline bar only carries the back button.
        .navigationBarTitleDisplayMode(.inline)
        .safeAreaInset(edge: .bottom) {
            stickyBottomBar
        }
        .task {
            await viewModel.load()
        }
    }

    // MARK: - Header

    private var headerSection: some View {
        let visit = viewModel.visit
        let jobTypes = viewModel.brief?.jobTypes ?? visit.jobTypes
        return VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xxs) {
            Text(visit.streetAddress)
                .reonicHeadline()
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityAddTraits(.isHeader)
            Text(visit.fullAddressLine)
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textBody)
            if !jobTypes.isEmpty {
                ReonicBadgeRow(items: jobTypes.map { ReonicBadgeItem(jobType: $0) })
                    .padding(.top, ReonicTheme.Spacing.xxs)
            }
            Text(visit.status.quietLabel)
                .font(ReonicTheme.Typography.label)
                .foregroundStyle(statusColor(for: visit.status))
                .padding(.top, ReonicTheme.Spacing.xxs)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

    private func statusColor(for status: VisitStatus) -> Color {
        switch status {
        case .needsFollowUp: return ReonicTheme.Colors.warning
        case .submitted, .forcePassed: return ReonicTheme.Colors.success
        case .notStarted, .inProgress: return ReonicTheme.Colors.textSecondary
        }
    }

    // MARK: - Watch-outs

    @ViewBuilder
    private var watchOutsSection: some View {
        let hints = viewModel.brief?.priorRiskHints ?? []
        if !hints.isEmpty {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.sm) {
                Text("Watch-outs")
                    .reonicTitle()
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .accessibilityAddTraits(.isHeader)

                ReonicCard(padding: 0) {
                    VStack(spacing: 0) {
                        ForEach(Array(hints.enumerated()), id: \.element.id) { index, hint in
                            if index > 0 {
                                Divider().padding(.leading, ReonicTheme.Spacing.md)
                            }
                            watchOutRow(hint)
                        }
                    }
                }
            }
        }
    }

    private func watchOutRow(_ hint: PriorRiskHint) -> some View {
        ReonicFlagRow(
            systemImage: hint.severity.systemImage,
            tint: severityColor(hint.severity),
            title: hint.title,
            detail: hint.detail,
            extraDetail: hint.costDeltaLabel
        ) {
            if let category = ReonicCategory.infer(from: "\(hint.title) \(hint.detail)") {
                ReonicCategoryBadge(category)
                    .padding(.top, ReonicTheme.Spacing.xxs)
            }
        }
        .padding(ReonicTheme.Spacing.md)
        .accessibilityElement(children: .combine)
    }

    private func severityColor(_ severity: FlagSeverity) -> Color {
        switch severity {
        case .info: return ReonicTheme.Colors.textSecondary
        case .warning: return ReonicTheme.Colors.warning
        case .critical: return ReonicTheme.Colors.danger
        }
    }

    // MARK: - Details (collapsed)

    private var detailsSection: some View {
        ReonicCard(padding: 0) {
            VStack(alignment: .leading, spacing: 0) {
                Button {
                    withAnimation(reduceMotion ? nil : .easeOut(duration: 0.2)) {
                        showsDetails.toggle()
                    }
                } label: {
                    HStack {
                        Text("Details")
                            .font(ReonicTheme.Typography.bodyStrong)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        Spacer(minLength: ReonicTheme.Spacing.xs)
                        Image(systemName: showsDetails ? "chevron.up" : "chevron.down")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.chevron)
                            .accessibilityHidden(true)
                    }
                    .padding(.horizontal, ReonicTheme.Spacing.md)
                    .frame(maxWidth: .infinity, minHeight: ReonicTheme.Metrics.minButtonHeight, alignment: .leading)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.reonicPressable)
                .accessibilityValue(showsDetails ? "Expanded" : "Collapsed")
                .accessibilityHint(showsDetails ? "Hides the visit details" : "Shows the visit details")

                if showsDetails {
                    VStack(alignment: .leading, spacing: ReonicTheme.Spacing.md) {
                        detailBlock(
                            title: "Job",
                            text: viewModel.brief?.jobDescription ?? viewModel.visit.jobDescription
                        )

                        if let houseLine = houseLine {
                            detailBlock(title: "House", text: houseLine)
                        }

                        if let summary = viewModel.brief?.objectSummary, !summary.isEmpty {
                            Text(summary)
                                .font(ReonicTheme.Typography.body)
                                .foregroundStyle(ReonicTheme.Colors.textBody)
                                .fixedSize(horizontal: false, vertical: true)
                        }

                        if let notes = viewModel.brief?.collectedNotes, !notes.isEmpty {
                            detailBlock(title: "Notes", text: notes.joined(separator: "\n"))
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, ReonicTheme.Spacing.md)
                    .padding(.bottom, ReonicTheme.Spacing.md)
                }
            }
        }
    }

    private var houseLine: String? {
        guard let brief = viewModel.brief else { return nil }
        var parts: [String] = []
        if let building = brief.buildingType { parts.append(building.displayName) }
        if let year = brief.constructionYear {
            parts.append("Built \(year)")
        } else if let era = brief.eraLabel {
            parts.append(era)
        }
        return parts.isEmpty ? nil : parts.joined(separator: " \u{00B7} ")
    }

    private func detailBlock(title: String, text: String) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title)
                .font(ReonicTheme.Typography.label)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)
            Text(text)
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textBody)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    // MARK: - Checklist error and storage warning

    @ViewBuilder
    private var checklistErrorSection: some View {
        if viewModel.checklist == nil, !viewModel.isLoadingChecklist, let error = viewModel.errorMessage {
            VStack(alignment: .leading, spacing: 12) {
                Text(error)
                    .font(ReonicTheme.Typography.body)
                    .foregroundStyle(ReonicTheme.Colors.danger)
                    .fixedSize(horizontal: false, vertical: true)
                ReonicSecondaryButton(title: "Try again", systemImage: "arrow.clockwise") {
                    Task { await viewModel.retryChecklistLoad() }
                }
            }
        }
    }

    private func storageWarningCard(message: String) -> some View {
        ReonicCard(padding: ReonicTheme.Spacing.md) {
            HStack(alignment: .firstTextBaseline, spacing: ReonicTheme.Spacing.sm) {
                Image(systemName: "externaldrive.badge.exclamationmark")
                    .font(.body.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.danger)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 4) {
                    Text("Low storage")
                        .font(ReonicTheme.Typography.bodyStrong)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Text(message)
                        .font(ReonicTheme.Typography.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .accessibilityElement(children: .combine)
        }
    }

    // MARK: - Bottom bar

    private var stickyBottomBar: some View {
        VStack(spacing: 0) {
            Divider()
            ReonicPrimaryButton(
                title: viewModel.primaryButtonTitle,
                minHeight: ReonicTheme.Metrics.primaryCTAHeight,
                isLoading: viewModel.isLoadingChecklist,
                isDisabled: !viewModel.canStartAudit,
                action: onStartAudit
            )
            .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
            .padding(.top, ReonicTheme.Spacing.sm)
            .padding(.bottom, ReonicTheme.Spacing.xs)
        }
        .background(ReonicTheme.Colors.canvas)
    }
}
