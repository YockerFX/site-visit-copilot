import SwiftUI

struct VoiceCopilotView: View {
    @Bindable var workspace: VisitWorkspaceViewModel
    @Binding var selectedTab: AppTab
    var storage: LocalStorageStore = LocalStorageStore()

    @State private var showFullChecklist = false
    @State private var handsFreeMode = false
    @State private var skippedItemIds: Set<String> = []
    @State private var editingFreetextItem: ItemDef?
    @State private var freetextDraft = ""
    @State private var isShowingCustomerSignOff = false
    @State private var signedBundleRecords: [StepSignatureRecord] = []

    private var isVoiceActive: Bool {
        workspace.isRecording || workspace.isLiveStreaming
    }

    var body: some View {
        NavigationStack {
            ZStack(alignment: .bottom) {
                ScrollView {
                    VStack(alignment: .leading, spacing: 20) {
                        if !workspace.config.hasToken {
                            setupBanner
                        }

                        if let error = workspace.errorMessage {
                            errorBanner(error)
                        }

                        if let visit = workspace.visit {
                            visitProgressHeader(visit)

                            if !visit.flags.isEmpty {
                                flagsBanner(visit.flags)
                            }

                            if isVoiceActive || workspace.isUploadingVoice || !workspace.lastCopilotReply.isEmpty {
                                copilotFeedbackCard(visit)
                            }

                            if let nextPair = nextGuidedItem(in: visit) {
                                nextStepCard(
                                    itemDef: nextPair.item,
                                    state: nextPair.state,
                                    remainingCount: remainingOpenCount(in: visit)
                                )
                            } else {
                                allDoneCard
                            }

                            customerSignOffCard(visit)

                            checklistOverviewSection(visit)
                        } else if workspace.isLoading {
                            VStack(spacing: 14) {
                                ProgressView()
                                    .controlSize(.large)
                                Text("Loading visit…")
                                    .font(.headline)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            }
                            .frame(maxWidth: .infinity, minHeight: 260)
                        } else {
                            emptyVisitState
                        }
                    }
                    .padding(.horizontal, 18)
                    .padding(.top, 8)
                    .padding(.bottom, 180)
                }
                .background(ReonicTheme.Colors.canvas)

                if workspace.visit != nil && workspace.config.hasToken {
                    floatingVoiceDock
                        .padding(.bottom, 68)
                }
            }
            .fullScreenCover(isPresented: $isShowingCustomerSignOff) {
                if let visit = workspace.visit {
                    CustomerSignOffView(
                        visitId: visit.visitId,
                        visitTitle: formattedVisitTitle,
                        defaultSignerName: "Homeowner",
                        steps: SignableBundleStep.buildSteps(from: visit),
                        persistSignatureImage: { stepId, pngData in
                            let clientId = "sig-\(visit.visitId)-\(stepId)-\(UUID().uuidString.prefix(8))"
                            let url = try await storage.writeMedia(
                                data: pngData,
                                clientId: clientId,
                                fileExtension: "png"
                            )
                            return url.path
                        },
                        onSkipSignOff: {
                            isShowingCustomerSignOff = false
                        },
                        onCompleteBundle: { records in
                            signedBundleRecords = records
                            isShowingCustomerSignOff = false
                        }
                    )
                }
            }
            .navigationTitle(formattedVisitTitle)
            .navigationBarTitleDisplayMode(.large)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        handsFreeMode.toggle()
                        if isVoiceActive {
                            Task {
                                if workspace.isRecording {
                                    await workspace.togglePushToTalk()
                                } else if workspace.isLiveStreaming {
                                    await workspace.toggleLiveVoice()
                                }
                            }
                        }
                    } label: {
                        Label(
                            handsFreeMode ? "Hands-Free On" : "Push-to-Talk",
                            systemImage: handsFreeMode ? "dot.radiowaves.left.and.right" : "mic"
                        )
                        .font(.caption.weight(.semibold))
                    }
                    .tint(handsFreeMode ? .indigo : .secondary)
                }
            }
            .sheet(item: $editingFreetextItem) { item in
                NavigationStack {
                    Form {
                        Section {
                            Text(item.title)
                                .font(.headline)
                            TextField("Type answer…", text: $freetextDraft, axis: .vertical)
                                .font(.body)
                                .lineLimit(3...6)
                        }
                    }
                    .navigationTitle("Add Note")
                    .navigationBarTitleDisplayMode(.inline)
                    .toolbar {
                        ToolbarItem(placement: .cancellationAction) {
                            Button("Cancel") { editingFreetextItem = nil }
                        }
                        ToolbarItem(placement: .confirmationAction) {
                            Button("Save") {
                                let targetId = item.id
                                let draft = freetextDraft
                                editingFreetextItem = nil
                                Task { await workspace.saveFreetext(itemId: targetId, text: draft) }
                            }
                            .bold()
                        }
                    }
                }
                .presentationDetents([.medium])
            }
        }
    }

    private var formattedVisitTitle: String {
        guard let id = workspace.visit?.visitId else { return "Site Visit" }
        return id.replacingOccurrences(of: "-", with: " ").capitalized
    }

    // MARK: - Calm Progress Header

    private func visitProgressHeader(_ visit: ChecklistVisit) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .firstTextBaseline) {
                VStack(alignment: .leading, spacing: 3) {
                    Text("\(visit.summary.filledItems) of \(visit.summary.totalActiveItems) items done")
                        .font(.headline)
                    Text(
                        visit.summary.requiredMissingItems > 0
                            ? "\(visit.summary.requiredMissingItems) required items left"
                            : "All required items complete"
                    )
                    .font(.subheadline)
                    .foregroundStyle(visit.summary.requiredMissingItems > 0 ? Color.secondary : Color.green)
                }
                Spacer()
                Text("\(Int(visit.summary.completionPct.rounded()))%")
                    .font(.title2.bold())
                    .foregroundStyle(.blue)
            }

            ProgressView(value: visit.summary.completionPct, total: 100)
                .tint(.blue)
                .scaleEffect(x: 1, y: 1.6, anchor: .center)
        }
        .padding(18)
        .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 20))
    }

    // MARK: - Copilot Live Feedback

    private func copilotFeedbackCard(_ visit: ChecklistVisit) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            if isVoiceActive {
                HStack(spacing: 10) {
                    Circle()
                        .fill(Color.red)
                        .frame(width: 12, height: 12)
                    Text(workspace.isLiveStreaming ? "Listening continuously…" : "Listening — just talk")
                        .font(.headline)
                        .foregroundStyle(.red)
                    Spacer()
                }

                ProgressView(value: Double(workspace.audioLevel), total: 1.0)
                    .tint(.red)

                if !workspace.livePartialText.isEmpty {
                    Text("“\(workspace.livePartialText)”")
                        .font(.title3.weight(.medium))
                        .foregroundStyle(.primary)
                        .padding(.top, 2)
                }
            } else if workspace.isUploadingVoice {
                HStack(spacing: 12) {
                    ProgressView()
                    Text("Saving your answers…")
                        .font(.headline)
                        .foregroundStyle(.secondary)
                }
            } else {
                if !workspace.lastUpdatedItemIds.isEmpty {
                    let updatedTitles = workspace.lastUpdatedItemIds.compactMap { visit.items[$0]?.title }
                    VStack(alignment: .leading, spacing: 6) {
                        Label(
                            updatedTitles.count == 1
                                ? "1 item filled automatically"
                                : "\(updatedTitles.count) items filled automatically",
                            systemImage: "checkmark.circle.fill"
                        )
                        .font(.headline)
                        .foregroundStyle(.green)

                        ForEach(updatedTitles.prefix(3), id: \.self) { title in
                            Text("• \(title)")
                                .font(.subheadline)
                                .foregroundStyle(.primary)
                        }
                    }
                }

                if !workspace.lastCopilotReply.isEmpty {
                    HStack(alignment: .center, spacing: 12) {
                        VStack(alignment: .leading, spacing: 3) {
                            Text("Copilot")
                                .font(.caption.bold())
                                .foregroundStyle(.blue)
                            Text(workspace.lastCopilotReply)
                                .font(.body)
                        }
                        Spacer()
                        Button {
                            Task { await workspace.replayLastReply() }
                        } label: {
                            Image(systemName: workspace.isSpeaking ? "speaker.wave.3.fill" : "speaker.wave.2.circle.fill")
                                .font(.system(size: 34))
                                .foregroundStyle(.blue)
                        }
                        .accessibilityLabel("Replay voice reply")
                    }
                    .padding(12)
                    .background(Color.blue.opacity(0.1), in: RoundedRectangle(cornerRadius: 14))
                }
            }
        }
        .padding(18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 20))
    }

    // MARK: - Guided Single Next-Step Card

    private func nextStepCard(itemDef: ItemDef, state: ItemState, remainingCount: Int) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Label("Next up", systemImage: "arrow.right.circle.fill")
                    .font(.subheadline.bold())
                    .foregroundStyle(.blue)
                Spacer()
                Text("\(remainingCount) left")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
            }

            Text(itemDef.title)
                .font(.title3.bold())
                .fixedSize(horizontal: false, vertical: true)

            if !itemDef.description.isEmpty {
                Text(itemDef.description)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }

            largeItemControl(itemDef: itemDef, state: state)

            HStack {
                Text(state.blockName)
                    .font(.caption.weight(.medium))
                    .foregroundStyle(.secondary)
                Spacer()
                Button {
                    skippedItemIds.insert(itemDef.id)
                } label: {
                    Label("Skip", systemImage: "forward.fill")
                        .font(.subheadline.weight(.semibold))
                }
                .buttonStyle(.bordered)
            }
            .padding(.top, 2)
        }
        .padding(18)
        .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 20))
        .overlay(
            RoundedRectangle(cornerRadius: 20)
                .stroke(Color.blue.opacity(0.25), lineWidth: 1.5)
        )
    }

    private var allDoneCard: some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.success) {
            VStack(spacing: 10) {
                Image(systemName: "checkmark.seal.fill")
                    .font(.system(size: 42))
                    .foregroundStyle(ReonicTheme.Colors.success)
                Text("All questions answered!")
                    .font(ReonicTheme.Typography.section)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Text("Hand the iPhone to the customer below to sign off all completed steps in landscape.")
                    .font(ReonicTheme.Typography.subhead)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .multilineTextAlignment(.center)
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 8)
        }
    }

    private func customerSignOffCard(_ visit: ChecklistVisit) -> some View {
        let steps = SignableBundleStep.buildSteps(from: visit)
        return ReonicAccentCard(accentColor: signedBundleRecords.isEmpty ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.success) {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Label(
                        signedBundleRecords.isEmpty ? "Customer Sign-Off Bundle" : "Customer Bundle Signed",
                        systemImage: signedBundleRecords.isEmpty ? "signature" : "checkmark.seal.fill"
                    )
                    .font(ReonicTheme.Typography.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Spacer()
                    ReonicChip(
                        title: signedBundleRecords.isEmpty ? "\(steps.count) STEPS" : "\(signedBundleRecords.count) SIGNED",
                        foreground: signedBundleRecords.isEmpty ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.success,
                        background: signedBundleRecords.isEmpty ? ReonicTheme.Colors.accentIndigoTint : ReonicTheme.Colors.successTint
                    )
                }

                Text(
                    signedBundleRecords.isEmpty
                        ? "Finished walking through the checklist? Flip the phone so the customer can sign all \(steps.count) steps together."
                        : "Signed by \(signedBundleRecords.first?.signerName ?? "Homeowner") · \(signedBundleRecords.count) step signature(s) saved."
                )
                .font(.footnote)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)

                ReonicPrimaryButton(
                    title: signedBundleRecords.isEmpty ? "Flip Screen & Collect Signatures" : "View / Re-Sign Bundle",
                    systemImage: "rectangle.portrait.rotate",
                    fillColor: signedBundleRecords.isEmpty ? ReonicTheme.Colors.accentIndigo : ReonicTheme.Colors.success,
                    minHeight: 50
                ) {
                    isShowingCustomerSignOff = true
                }
            }
        }
    }

    // MARK: - Clean Collapsible Checklist Overview

    private func checklistOverviewSection(_ visit: ChecklistVisit) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            Button {
                withAnimation(.easeInOut(duration: 0.2)) {
                    showFullChecklist.toggle()
                }
            } label: {
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Full Checklist")
                            .font(.headline)
                            .foregroundStyle(.primary)
                        Text(showFullChecklist ? "Hide list" : "View or edit all \(visit.summary.totalActiveItems) items")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                    Spacer()
                    Image(systemName: showFullChecklist ? "chevron.up.circle.fill" : "chevron.down.circle.fill")
                        .font(.title2)
                        .foregroundStyle(.blue)
                }
                .padding(18)
                .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 20))
            }
            .buttonStyle(.plain)

            if showFullChecklist {
                VStack(alignment: .leading, spacing: 14) {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 8) {
                            topicChip(title: "All", isSelected: workspace.selectedBlockName == nil) {
                                workspace.selectedBlockName = nil
                            }
                            ForEach(visit.template.blocks) { block in
                                topicChip(
                                    title: block.name,
                                    isSelected: workspace.selectedBlockName == block.name
                                ) {
                                    workspace.selectedBlockName = block.name
                                }
                            }
                        }
                    }

                    Picker("Filter", selection: $workspace.statusFilter) {
                        ForEach(ChecklistStatusFilter.allCases) { mode in
                            Text(mode.rawValue).tag(mode)
                        }
                    }
                    .pickerStyle(.segmented)

                    ForEach(workspace.filteredBlocks) { block in
                        let itemsInBlock = block.segments.flatMap(\.items).compactMap { itemDef -> (ItemDef, ItemState)? in
                            guard let st = visit.items[itemDef.id], workspace.matchesStatusFilter(st) else {
                                return nil
                            }
                            return (itemDef, st)
                        }

                        if !itemsInBlock.isEmpty {
                            VStack(alignment: .leading, spacing: 10) {
                                Text(block.name)
                                    .font(.title3.bold())
                                    .padding(.top, 4)

                                ForEach(itemsInBlock, id: \.0.id) { itemDef, state in
                                    compactItemCard(itemDef: itemDef, state: state)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    private func topicChip(title: String, isSelected: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(title)
                .font(.subheadline.weight(.semibold))
                .padding(.horizontal, 16)
                .padding(.vertical, 10)
                .background(
                    isSelected ? Color.blue : Color(.secondarySystemGroupedBackground),
                    in: Capsule()
                )
                .foregroundStyle(isSelected ? .white : .primary)
        }
        .buttonStyle(.plain)
    }

    private func compactItemCard(itemDef: ItemDef, state: ItemState) -> some View {
        let isJustUpdated = workspace.lastUpdatedItemIds.contains(itemDef.id)

        return VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 8) {
                Text(itemDef.title)
                    .font(.headline)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer()
                VStack(alignment: .trailing, spacing: 4) {
                    statusPill(state.status)
                    if state.lockedByUser {
                        Button {
                            Task { await workspace.unlockItem(itemId: itemDef.id) }
                        } label: {
                            Label("Locked", systemImage: "lock.fill")
                                .font(.caption2.bold())
                                .padding(.horizontal, 8)
                                .padding(.vertical, 3)
                                .background(Color.orange.opacity(0.18), in: Capsule())
                                .foregroundStyle(.orange)
                        }
                        .buttonStyle(.plain)
                    }
                }
            }

            largeItemControl(itemDef: itemDef, state: state)

            if let latest = state.evidence.last, let quote = latest.quote, !quote.isEmpty {
                Label("“\(quote)”", systemImage: "quote.bubble.fill")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(2)
            }
        }
        .padding(16)
        .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 16))
        .overlay(
            RoundedRectangle(cornerRadius: 16)
                .stroke(isJustUpdated ? Color.green : Color.clear, lineWidth: 2)
        )
    }

    // MARK: - Large Field-Ready Controls (>= 50 pt touch targets)

    @ViewBuilder
    private func largeItemControl(itemDef: ItemDef, state: ItemState) -> some View {
        switch itemDef.type {
        case "Radio":
            VStack(spacing: 8) {
                ForEach(itemDef.parts) { part in
                    let isSelected = state.selectedPartId == part.id
                    Button {
                        Task { await workspace.selectRadioPart(itemId: itemDef.id, partId: part.id) }
                    } label: {
                        HStack(spacing: 12) {
                            Image(systemName: isSelected ? "checkmark.circle.fill" : "circle")
                                .font(.title3)
                            Text(part.displayLabel)
                                .font(.body.weight(isSelected ? .semibold : .regular))
                                .multilineTextAlignment(.leading)
                            Spacer()
                        }
                        .padding(.horizontal, 14)
                        .frame(minHeight: 50)
                        .background(
                            isSelected ? Color.blue.opacity(0.16) : Color(.tertiarySystemGroupedBackground),
                            in: RoundedRectangle(cornerRadius: 14)
                        )
                        .foregroundStyle(isSelected ? .blue : .primary)
                    }
                    .buttonStyle(.plain)
                }
            }
        case "Checkbox":
            VStack(spacing: 8) {
                ForEach(itemDef.parts) { part in
                    let isChecked = state.selectedPartIds.contains(part.id)
                    Button {
                        Task { await workspace.toggleCheckboxPart(itemId: itemDef.id, partId: part.id) }
                    } label: {
                        HStack(spacing: 12) {
                            Image(systemName: isChecked ? "checkmark.square.fill" : "square")
                                .font(.title3)
                            Text(part.displayLabel)
                                .font(.body.weight(isChecked ? .semibold : .regular))
                                .multilineTextAlignment(.leading)
                            Spacer()
                        }
                        .padding(.horizontal, 14)
                        .frame(minHeight: 50)
                        .background(
                            isChecked ? Color.green.opacity(0.16) : Color(.tertiarySystemGroupedBackground),
                            in: RoundedRectangle(cornerRadius: 14)
                        )
                        .foregroundStyle(isChecked ? .green : .primary)
                    }
                    .buttonStyle(.plain)
                }
            }
        case "Freetext":
            Button {
                freetextDraft = state.textValue ?? ""
                editingFreetextItem = itemDef
            } label: {
                HStack {
                    Text(state.textValue ?? state.value?.displayText ?? "Tap to type or just speak…")
                        .font(.body)
                        .foregroundStyle(state.textValue == nil ? .secondary : .primary)
                        .multilineTextAlignment(.leading)
                    Spacer()
                    Image(systemName: "pencil.circle.fill")
                        .font(.title2)
                        .foregroundStyle(.blue)
                }
                .padding(14)
                .frame(minHeight: 52)
                .background(Color(.tertiarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 14))
            }
            .buttonStyle(.plain)
        case "Image":
            HStack(spacing: 10) {
                Image(systemName: "camera.fill")
                    .font(.title3)
                    .foregroundStyle(.blue)
                Text(state.attachmentIds.isEmpty ? "Photo still needed" : "\(state.attachmentIds.count) photo(s) saved")
                    .font(.body)
                    .foregroundStyle(.secondary)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color(.tertiarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 14))
        case "Signature":
            Label("On-site signature required", systemImage: "signature")
                .font(.body)
                .foregroundStyle(.purple)
                .padding(12)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.purple.opacity(0.1), in: RoundedRectangle(cornerRadius: 14))
        default:
            EmptyView()
        }
    }

    // MARK: - Single Giant Thumb-Zone Voice Button

    private var floatingVoiceDock: some View {
        VStack(spacing: 0) {
            Button {
                Task {
                    if handsFreeMode {
                        await workspace.toggleLiveVoice()
                    } else {
                        await workspace.togglePushToTalk()
                    }
                }
            } label: {
                HStack(spacing: 14) {
                    Image(systemName: isVoiceActive ? "stop.fill" : "mic.fill")
                        .font(.title.bold())
                    VStack(alignment: .leading, spacing: 2) {
                        Text(primaryButtonTitle)
                            .font(.title3.bold())
                            .lineLimit(1)
                        Text(primaryButtonSubtitle)
                            .font(.footnote)
                            .opacity(0.92)
                            .lineLimit(1)
                            .minimumScaleFactor(0.85)
                    }
                    Spacer()
                    if workspace.isUploadingVoice {
                        ProgressView()
                            .tint(.white)
                    }
                }
                .padding(.horizontal, 22)
                .frame(maxWidth: .infinity, minHeight: 72)
            }
            .buttonStyle(.borderedProminent)
            .buttonBorderShape(.capsule)
            .tint(isVoiceActive ? ReonicTheme.Colors.nowRed : ReonicTheme.Colors.accentIndigo)
            .shadow(color: ReonicTheme.Colors.accentIndigo.opacity(0.22), radius: 12, y: 6)
            .disabled(workspace.isUploadingVoice)
            .padding(.horizontal, 18)
            .padding(.bottom, 12)
        }
        .background(
            LinearGradient(
                colors: [ReonicTheme.Colors.canvas.opacity(0), ReonicTheme.Colors.canvas],
                startPoint: .top,
                endPoint: .bottom
            )
            .ignoresSafeArea()
        )
    }

    private var primaryButtonTitle: String {
        if workspace.isUploadingVoice { return "Saving…" }
        if isVoiceActive { return "Done — Fill Checklist" }
        return handsFreeMode ? "Start Hands-Free" : "Tap to Talk"
    }

    private var primaryButtonSubtitle: String {
        if workspace.isUploadingVoice { return "Just a second…" }
        if isVoiceActive { return "Tap when you finish speaking" }
        return handsFreeMode ? "Listens continuously & fills automatically" : "Just talk — I'll fill in the checklist"
    }

    // MARK: - Alerts & Helpers

    private func flagsBanner(_ flags: [ChecklistFlag]) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Label(
                flags.count == 1 ? "1 item needs attention" : "\(flags.count) items need attention",
                systemImage: "exclamationmark.triangle.fill"
            )
            .font(.headline)
            .foregroundStyle(.red)

            ForEach(flags) { flag in
                Text("• \(flag.text)")
                    .font(.subheadline)
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.red.opacity(0.12), in: RoundedRectangle(cornerRadius: 16))
    }

    private var setupBanner: some View {
        VStack(alignment: .leading, spacing: 10) {
            Label("Not connected yet", systemImage: "wifi.exclamationmark")
                .font(.headline)
                .foregroundStyle(.orange)
            Text("Open Settings once to connect your backend.")
                .font(.subheadline)
                .foregroundStyle(.secondary)
            Button {
                selectedTab = .settings
            } label: {
                Text("Open Settings")
                    .font(.headline)
                    .frame(maxWidth: .infinity, minHeight: 50)
            }
            .buttonStyle(.borderedProminent)
            .tint(.orange)
        }
        .padding(18)
        .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 20))
    }

    private func errorBanner(_ message: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: "exclamationmark.circle.fill")
                .foregroundStyle(.red)
            Text(message)
                .font(.subheadline)
            Spacer()
            Button {
                workspace.errorMessage = nil
            } label: {
                Image(systemName: "xmark.circle.fill")
                    .foregroundStyle(.secondary)
            }
        }
        .padding(14)
        .background(Color.red.opacity(0.12), in: RoundedRectangle(cornerRadius: 14))
    }

    private func statusPill(_ status: String) -> some View {
        let (label, color): (String, Color) = switch status {
        case "filled":
            ("Done", .green)
        case "conflict":
            ("Review", .red)
        case "needs_human":
            ("Signature", .purple)
        default:
            ("Open", .secondary)
        }
        return Text(label)
            .font(.caption.bold())
            .padding(.horizontal, 10)
            .padding(.vertical, 4)
            .background(color.opacity(0.16), in: Capsule())
            .foregroundStyle(color)
    }

    private func openFillablePairs(in visit: ChecklistVisit) -> [(item: ItemDef, state: ItemState)] {
        var result: [(ItemDef, ItemState)] = []
        for block in visit.template.blocks {
            for seg in block.segments {
                for item in seg.items {
                    guard item.type == "Radio" || item.type == "Checkbox" || item.type == "Freetext",
                          let state = visit.items[item.id],
                          state.status == "missing" || state.status == "conflict"
                    else { continue }
                    result.append((item, state))
                }
            }
        }
        return result
    }

    private func nextGuidedItem(in visit: ChecklistVisit) -> (item: ItemDef, state: ItemState)? {
        let open = openFillablePairs(in: visit)
        if let preferred = open.first(where: { $0.state.required && !skippedItemIds.contains($0.item.id) }) {
            return preferred
        }
        if let anyUnskipped = open.first(where: { !skippedItemIds.contains($0.item.id) }) {
            return anyUnskipped
        }
        return open.first
    }

    private func remainingOpenCount(in visit: ChecklistVisit) -> Int {
        openFillablePairs(in: visit).count
    }

    private var emptyVisitState: some View {
        ContentUnavailableView {
            Label("No visit loaded", systemImage: "house")
        } description: {
            Text("Tap below to load your current site visit.")
        } actions: {
            Button("Load Visit") {
                Task { await workspace.refreshWorkspace(createDefaultIfMissing: true) }
            }
            .buttonStyle(.borderedProminent)
            .controlSize(.large)
        }
        .padding(.vertical, 40)
    }
}

#Preview {
    let cfg = AppConfig()
    return VoiceCopilotView(workspace: VisitWorkspaceViewModel(config: cfg), selectedTab: .constant(.copilot))
}
