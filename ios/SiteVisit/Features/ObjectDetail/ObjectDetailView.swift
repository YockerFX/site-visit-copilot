import SwiftUI

struct ObjectDetailView: View {
    enum VisitTab: String, CaseIterable, Identifiable {
        case overview = "Overview"
        case checklist = "Checklist"
        case photos = "Photos"
        var id: String { rawValue }
    }

    @Bindable var viewModel: ObjectDetailViewModel
    let apiClient: APIClient?
    let auditSessionProvider: (AuditChecklist) -> AuditSessionViewModel
    let onStartWalkthrough: () -> Void
    let onCaptureSlot: (String) -> Void
    let onOpenReview: () -> Void

    @State private var selectedTab: VisitTab = .overview
    @State private var selectedFlag: VisitFlagItem?
    @State private var inlineSession: AuditSessionViewModel?

    var body: some View {
        VStack(spacing: 0) {
            Picker("Section", selection: $selectedTab) {
                ForEach(VisitTab.allCases) { tab in
                    Text(tab.rawValue).tag(tab)
                }
            }
            .pickerStyle(.segmented)
            .accessibilityIdentifier("detail.sections")
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(ReonicTheme.Colors.card)

            Divider()

            Group {
                switch selectedTab {
                case .overview:
                    overviewContent
                case .checklist:
                    checklistContent
                case .photos:
                    photosContent
                }
            }
        }
        .background(ReonicTheme.Colors.canvas)
        .navigationTitle(viewModel.visit.streetAddress)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button {
                    Task { await viewModel.refresh() }
                } label: {
                    Image(systemName: "arrow.clockwise")
                }
                .accessibilityLabel("Refresh visit")
            }
        }
        .safeAreaInset(edge: .bottom) {
            bottomActionBar
        }
        .sheet(item: $selectedFlag) { flag in
            FlagDetailSheet(flag: flag) { status, note in
                Task {
                    await viewModel.resolveFlag(flag, status: status, note: note)
                }
            }
        }
        .task {
            #if DEBUG
            if let rawTab = ProcessInfo.processInfo.environment["SITEVISIT_AUTO_VISIT_TAB"] {
                switch rawTab.lowercased() {
                case "checklist": selectedTab = .checklist
                case "photos": selectedTab = .photos
                default: selectedTab = .overview
                }
            }
            #endif
            await viewModel.load()
            if let checklist = viewModel.checklist, inlineSession == nil {
                let session = auditSessionProvider(checklist)
                await session.loadPersistedSession()
                inlineSession = session
            }
        }
        .onChange(of: viewModel.checklist) { _, updated in
            if let updated {
                if let existing = inlineSession {
                    existing.applyRefreshedChecklist(updated)
                } else {
                    inlineSession = auditSessionProvider(updated)
                }
            }
        }
    }

    // MARK: - Overview Tab

    private var overviewContent: some View {
        List {
            if let errorMessage = viewModel.errorMessage {
                Section {
                    HStack(spacing: 10) {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .foregroundStyle(ReonicTheme.Colors.warning)
                        Text(errorMessage)
                            .font(.footnote)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        Spacer()
                        Button("Retry") {
                            Task { await viewModel.retryChecklistLoad() }
                        }
                        .buttonStyle(.bordered)
                    }
                }
            }

            Section {
                VStack(alignment: .leading, spacing: 10) {
                    HStack(alignment: .firstTextBaseline) {
                        Text(viewModel.visit.scheduledWindow ?? "Scheduled Visit")
                            .font(.footnote.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                        Spacer()
                        StatusIndicatorLabel.forVisit(viewModel.visit.status)
                    }

                    VStack(alignment: .leading, spacing: 3) {
                        Text(viewModel.visit.streetAddress)
                            .font(.title3.weight(.bold))
                        Text(headerSubtitle)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .lineLimit(1)
                    }

                    if !viewModel.visit.jobTypes.isEmpty {
                        ReonicBadgeRow(items: viewModel.visit.jobTypes.map { ReonicBadgeItem(jobType: $0) })
                    }

                    if let checklist = viewModel.checklist, !checklist.allSlots.isEmpty {
                        let done = checklist.completedAnyCount
                        let total = checklist.allSlots.count
                        VStack(alignment: .leading, spacing: 6) {
                            HStack {
                                Text("Checklist Progress")
                                    .font(.footnote)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                Spacer()
                                Text("\(done) of \(total) filled")
                                    .accessibilityIdentifier("detail.progress")
                                    .font(.footnote.weight(.medium).monospacedDigit())
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            }
                            ProgressView(value: Double(done), total: Double(max(1, total)))
                                .tint(ReonicTheme.Colors.primaryBlue)
                        }
                        .padding(.top, 4)
                    }
                }
                .padding(.vertical, 4)
            }

            if let flags = viewModel.brief?.openFlags, !flags.isEmpty {
                Section("Attention Required (\(flags.count))") {
                    ForEach(flags) { flag in
                        Button {
                            selectedFlag = flag
                        } label: {
                            HStack(alignment: .top, spacing: 12) {
                                Image(systemName: flag.severity.systemImage)
                                    .font(.body)
                                    .foregroundStyle(flagColor(flag.severity))
                                    .padding(.top, 2)

                                VStack(alignment: .leading, spacing: 3) {
                                    Text(flag.title)
                                        .font(.subheadline.weight(.semibold))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    Text(flag.detail)
                                        .font(.footnote)
                                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                        .lineLimit(2)
                                    if let category = ReonicCategory.infer(from: "\(flag.title) \(flag.detail)") {
                                        ReonicCategoryBadge(category)
                                            .padding(.top, 2)
                                    }
                                }

                                Spacer(minLength: 6)

                                Image(systemName: "chevron.right")
                                    .font(.caption.weight(.semibold))
                                    .foregroundStyle(ReonicTheme.Colors.textTertiary)
                                    .padding(.top, 4)
                            }
                            .padding(.vertical, 3)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityIdentifier("detail.flag.\(flag.id)")
                    }
                }
            }

            if let brief = viewModel.brief, brief.hasCollectedData {
                Section("Building & Pre-Visit Context") {
                    if let year = brief.constructionYear {
                        LabeledContent("Built", value: "\(year)")
                    }
                    if let btype = brief.buildingType {
                        LabeledContent("Building", value: btype.displayName)
                    }
                    if let vnb = viewModel.visit.vnbName, !vnb.isEmpty {
                        LabeledContent("Grid Operator", value: vnb)
                    }
                    if let window = viewModel.visit.scheduledWindow, !window.isEmpty {
                        LabeledContent("Appointment", value: window)
                    }
                    if let summary = brief.objectSummary, !summary.isEmpty {
                        Text(summary)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }

                if !brief.priorRiskHints.isEmpty {
                    Section("Regional Checks to Verify") {
                        ForEach(brief.priorRiskHints) { hint in
                            VStack(alignment: .leading, spacing: 4) {
                                HStack(spacing: 8) {
                                    Image(systemName: hint.severity.systemImage)
                                        .font(.subheadline)
                                        .foregroundStyle(flagColor(hint.severity))
                                    Text(hint.title)
                                        .font(.subheadline.weight(.semibold))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    Spacer()
                                    if let norm = hint.normReference {
                                        Text(norm)
                                            .font(.caption)
                                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                    }
                                }
                                Text(hint.detail)
                                    .font(.footnote)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                if let category = ReonicCategory.infer(from: "\(hint.title) \(hint.detail)") {
                                    ReonicCategoryBadge(category)
                                        .padding(.top, 2)
                                }
                            }
                            .padding(.vertical, 3)
                        }
                    }
                }
            }
        }
        .listStyle(.insetGrouped)
        .refreshable {
            await viewModel.refresh()
        }
    }

    // MARK: - Checklist Tab

    @ViewBuilder
    private var checklistContent: some View {
        if let session = inlineSession {
            ManualChecklistView(
                viewModel: session,
                apiClient: apiClient,
                focusSlotId: nil,
                showBottomSubmitButton: false,
                onRequestCameraForSlot: { slot in
                    onCaptureSlot(slot.id)
                },
                onSubmitAudit: onOpenReview
            )
        } else if viewModel.isLoadingChecklist {
            VStack(spacing: 12) {
                ProgressView()
                Text("Loading checklist...")
                    .font(.subheadline)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else {
            ContentUnavailableView {
                Label("Checklist Unavailable", systemImage: "checklist")
            } description: {
                Text(viewModel.errorMessage ?? "Pull to refresh or retry loading.")
            } actions: {
                Button("Retry") {
                    Task { await viewModel.retryChecklistLoad() }
                }
                .buttonStyle(.borderedProminent)
            }
        }
    }

    // MARK: - Photos Tab

    private var photosContent: some View {
        let photoSlots = viewModel.checklist?.allSlots.filter { $0.kind == .photo } ?? []
        let remotePhotos = viewModel.brief?.pinnedPhotos ?? []
        let localPhotos = inlineSession?.capturedPhotos ?? []
        let missingRequired = photoSlots.filter { $0.required && $0.status == .pending && $0.remoteAttachmentIds.isEmpty && $0.capturedPhotoIds.isEmpty }

        return List {
            if !missingRequired.isEmpty {
                Section("Missing Required Photos (\(missingRequired.count))") {
                    ForEach(missingRequired) { slot in
                        Button {
                            onCaptureSlot(slot.id)
                        } label: {
                            HStack(spacing: 12) {
                                Image(systemName: "camera.badge.ellipsis")
                                    .foregroundStyle(ReonicTheme.Colors.warning)
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(slot.title)
                                        .font(.subheadline.weight(.medium))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    Text("Tap to capture")
                                        .font(.caption)
                                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                }
                                Spacer()
                                Image(systemName: "chevron.right")
                                    .font(.caption.weight(.semibold))
                                    .foregroundStyle(ReonicTheme.Colors.textTertiary)
                            }
                            .padding(.vertical, 2)
                        }
                        .buttonStyle(.plain)
                    }
                }
            }

            if !remotePhotos.isEmpty || !localPhotos.isEmpty {
                Section("Captured Photos (\(remotePhotos.count + localPhotos.count))") {
                    LazyVGrid(columns: [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)], spacing: 12) {
                        ForEach(localPhotos) { photo in
                            VStack(alignment: .leading, spacing: 4) {
                                LocalPhotoImage(url: photo.resolvedFileURL)
                                    .frame(height: 124)
                                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                                let categoryCaption = photo.detectedCategory.flatMap { $0 == .other ? nil : $0.displayName }
                                if let caption = photo.description ?? photo.dynamicLabel ?? categoryCaption, !caption.isEmpty {
                                    Text(caption)
                                        .font(.caption)
                                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                        .lineLimit(1)
                                }
                            }
                        }

                        ForEach(remotePhotos) { photo in
                            VStack(alignment: .leading, spacing: 4) {
                                AuthedRemoteImage(
                                    visitId: viewModel.visit.id,
                                    photoId: photo.id,
                                    apiClient: apiClient
                                )
                                .frame(height: 124)
                                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))

                                Text(photo.label)
                                    .font(.caption)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                    .lineLimit(1)
                            }
                        }
                    }
                    .padding(.vertical, 6)
                }
            } else {
                Section {
                    ContentUnavailableView(
                        "No Photos Yet",
                        systemImage: "photo.on.rectangle.angled",
                        description: Text("Start a walkthrough to capture photos while talking with the homeowner.")
                    )
                    .padding(.vertical, 24)
                }
                .listRowBackground(Color.clear)
            }
        }
        .listStyle(.insetGrouped)
    }

    // MARK: - Pinned Bottom Action Bar

    private var bottomActionBar: some View {
        HStack(spacing: 10) {
            ReonicPrimaryButton(
                title: viewModel.primaryButtonTitle,
                systemImage: "camera.fill",
                isDisabled: !viewModel.canStartAudit,
                action: onStartWalkthrough
            )
            .accessibilityIdentifier("detail.start")

            Button(action: onOpenReview) {
                VStack(spacing: 2) {
                    Image(systemName: "checkmark.shield")
                        .font(.body.weight(.semibold))
                    Text("Review")
                        .font(.caption2.weight(.semibold))
                }
                .foregroundStyle(viewModel.canStartAudit ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.textTertiary)
                .frame(width: 72, height: ReonicTheme.Metrics.primaryCTAHeight)
                .background(
                    RoundedRectangle(cornerRadius: ReonicTheme.Metrics.buttonCornerRadius, style: .continuous)
                        .fill(ReonicTheme.Colors.card)
                )
                .overlay(
                    RoundedRectangle(cornerRadius: ReonicTheme.Metrics.buttonCornerRadius, style: .continuous)
                        .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
                )
            }
            .buttonStyle(ReonicTactileButtonStyle())
            .disabled(!viewModel.canStartAudit)
            .accessibilityIdentifier("detail.review")
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .background(.bar)
    }

    private var headerSubtitle: String {
        [viewModel.visit.homeownerName, viewModel.visit.fullAddressLine]
            .compactMap { $0 }
            .filter { !$0.isEmpty }
            .joined(separator: " · ")
    }

    private func flagColor(_ severity: FlagSeverity) -> Color {
        switch severity {
        case .critical: return ReonicTheme.Colors.danger
        case .warning: return ReonicTheme.Colors.warning
        case .info: return ReonicTheme.Colors.primaryBlue
        }
    }
}

private struct FlagDetailSheet: View {
    let flag: VisitFlagItem
    let onResolve: (String, String?) -> Void

    @Environment(\.dismiss) private var dismiss
    @State private var note = ""

    var body: some View {
        NavigationStack {
            Form {
                Section("Finding") {
                    HStack(spacing: 8) {
                        StatusIndicatorLabel.forSeverity(flag.severity)
                        Spacer()
                        if let reason = flag.reason {
                            Text(reason.replacingOccurrences(of: "_", with: " ").capitalized)
                                .font(.caption)
                                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        }
                    }

                    Text(flag.title)
                        .font(.headline)

                    Text(flag.detail)
                        .font(.subheadline)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }

                Section("On-Site Note (Optional)") {
                    TextField("Add clarification for the planner...", text: $note, axis: .vertical)
                        .lineLimit(2...5)
                }

                Section {
                    Button {
                        onResolve("confirmed", note.isEmpty ? "Verified on site" : note)
                        dismiss()
                    } label: {
                        Label("Confirm Finding on Site", systemImage: "checkmark.circle.fill")
                            .accessibilityIdentifier("flag.confirm")
                            .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                    }

                    Button {
                        onResolve("dismissed", note.isEmpty ? "Not present on site" : note)
                        dismiss()
                    } label: {
                        Label("Dismiss (Not Applicable)", systemImage: "xmark.circle")
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }
            }
            .navigationTitle("Review Flag")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close") { dismiss() }
                }
            }
        }
    }
}
