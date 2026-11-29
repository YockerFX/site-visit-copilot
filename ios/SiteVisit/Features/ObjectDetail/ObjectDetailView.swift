import SwiftUI

struct ObjectDetailView: View {
    @Bindable var viewModel: ObjectDetailViewModel
    let onStartAudit: () -> Void

    @State private var showsDetails = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                if let storageWarning = viewModel.lowStorageWarning {
                    storageWarningCard(message: storageWarning)
                }
                headerSection
                watchOutsSection
                detailsSection
                checklistErrorSection
            }
            .padding(.horizontal, 20)
            .padding(.top, 8)
            .padding(.bottom, 32)
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationTitle("Visit")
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
        let scope = jobTypes.map(\.displayName).joined(separator: " \u{00B7} ")
        return VStack(alignment: .leading, spacing: 6) {
            Text(visit.streetAddress)
                .reonicHeadline()
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
            Text(visit.fullAddressLine)
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textBody)
            if !scope.isEmpty {
                Text(scope)
                    .font(ReonicTheme.Typography.caption)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Text(visit.status.quietLabel)
                .font(ReonicTheme.Typography.label)
                .foregroundStyle(statusColor(for: visit.status))
                .padding(.top, 2)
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
            VStack(alignment: .leading, spacing: 12) {
                Text("Watch-outs")
                    .reonicTitle()
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                ReonicCard(padding: 0) {
                    VStack(spacing: 0) {
                        ForEach(Array(hints.enumerated()), id: \.element.id) { index, hint in
                            if index > 0 {
                                Divider().padding(.leading, 52)
                            }
                            watchOutRow(hint)
                        }
                    }
                }
            }
        }
    }

    private func watchOutRow(_ hint: PriorRiskHint) -> some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: hint.severity.systemImage)
                .font(.title3)
                .foregroundStyle(severityColor(hint.severity))
                .frame(width: 28)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) {
                Text(hint.title)
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
                Text(hint.detail)
                    .font(ReonicTheme.Typography.caption)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .fixedSize(horizontal: false, vertical: true)
                if let cost = hint.costDeltaLabel, !cost.isEmpty {
                    Text(cost)
                        .font(ReonicTheme.Typography.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(16)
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
        ReonicCard(padding: 18) {
            DisclosureGroup(isExpanded: $showsDetails) {
                VStack(alignment: .leading, spacing: 14) {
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
                .padding(.top, 14)
            } label: {
                Text("Details")
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .frame(maxWidth: .infinity, minHeight: 32, alignment: .leading)
            }
            .tint(ReonicTheme.Colors.textBody)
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
        ReonicCard(padding: 18) {
            HStack(alignment: .top, spacing: 12) {
                Image(systemName: "externaldrive.badge.exclamationmark")
                    .font(.title3)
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
            .padding(.horizontal, 20)
            .padding(.top, 12)
            .padding(.bottom, 8)
        }
        .background(ReonicTheme.Colors.canvas)
    }
}
