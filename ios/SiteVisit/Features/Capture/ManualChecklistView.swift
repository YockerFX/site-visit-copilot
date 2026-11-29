import SwiftUI

struct ManualChecklistView: View {
    enum FilterMode: String, CaseIterable, Identifiable {
        case all = "All"
        case remaining = "To Do"
        case flagged = "Flagged"
        var id: String { rawValue }
    }

    @Bindable var viewModel: AuditSessionViewModel
    var apiClient: APIClient? = nil
    let focusSlotId: String?
    var showBottomSubmitButton: Bool = true
    var onRequestCameraForSlot: ((ChecklistSlot) -> Void)? = nil
    let onSubmitAudit: () -> Void

    @State private var filterMode: FilterMode = .all
    @State private var collapsedZoneIds: Set<String> = []
    @State private var editingSlot: ChecklistSlot?

    private func filteredSlots(in zone: ChecklistZone) -> [ChecklistSlot] {
        switch filterMode {
        case .all:
            return zone.slots
        case .remaining:
            return zone.slots.filter { $0.status == .pending || $0.status == .retakeNeeded }
        case .flagged:
            return zone.slots.filter { $0.hasConflict || $0.hasHazard || $0.status == .retakeNeeded || !$0.reviewReasons.isEmpty }
        }
    }

    private func countForFilter(_ mode: FilterMode) -> Int {
        switch mode {
        case .all:
            return viewModel.checklist.allSlots.count
        case .remaining:
            return viewModel.checklist.allSlots.filter { $0.status == .pending || $0.status == .retakeNeeded }.count
        case .flagged:
            return viewModel.checklist.allSlots.filter {
                $0.hasConflict || $0.hasHazard || $0.status == .retakeNeeded || !$0.reviewReasons.isEmpty
            }.count
        }
    }

    var body: some View {
        List {
            Section {
                HStack(spacing: 18) {
                    ForEach(FilterMode.allCases) { mode in
                        let isSelected = filterMode == mode
                        let count = countForFilter(mode)
                        Button {
                            withAnimation(.snappy(duration: 0.18)) {
                                filterMode = mode
                            }
                        } label: {
                            HStack(spacing: 4) {
                                Text(mode.rawValue)
                                    .font(.subheadline.weight(isSelected ? .semibold : .regular))
                                Text("\(count)")
                                    .font(.caption.weight(.medium).monospacedDigit())
                                    .foregroundStyle(isSelected ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.textTertiary)
                            }
                            .foregroundStyle(isSelected ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.textSecondary)
                            .padding(.vertical, 6)
                            .overlay(alignment: .bottom) {
                                if isSelected {
                                    Rectangle()
                                        .fill(ReonicTheme.Colors.primaryBlue)
                                        .frame(height: 2)
                                }
                            }
                        }
                        .buttonStyle(.plain)
                    }
                    Spacer()
                }
                .listRowInsets(EdgeInsets(top: 2, leading: 4, bottom: 2, trailing: 4))
                .listRowBackground(Color.clear)
            }

            if let error = viewModel.activeErrorMessage {
                Section {
                    HStack(spacing: 10) {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .foregroundStyle(ReonicTheme.Colors.warning)
                        Text(error)
                            .font(.footnote)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        Spacer()
                        Button("Dismiss") {
                            viewModel.clearError()
                        }
                        .font(.footnote.weight(.medium))
                    }
                }
            }

            ForEach(viewModel.checklist.zones) { zone in
                let visibleSlots = filteredSlots(in: zone)
                if !visibleSlots.isEmpty {
                    Section {
                        DisclosureGroup(
                            isExpanded: Binding(
                                get: { !collapsedZoneIds.contains(zone.id) },
                                set: { expanded in
                                    if expanded {
                                        collapsedZoneIds.remove(zone.id)
                                    } else {
                                        collapsedZoneIds.insert(zone.id)
                                    }
                                }
                            )
                        ) {
                            ForEach(visibleSlots) { slot in
                                Button {
                                    editingSlot = slot
                                } label: {
                                    ScannableChecklistRow(
                                        slot: slot,
                                        localPhotoCount: viewModel.capturedPhotos.filter { $0.slotId == slot.id }.count
                                    )
                                }
                                .buttonStyle(.plain)
                                .accessibilityIdentifier("checklist.slot.\(slot.id)")
                            }
                        } label: {
                            HStack(spacing: 8) {
                                Text(zone.title)
                                    .font(.headline)
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                Spacer()
                                Text("\(zone.completedCount)/\(zone.slots.count)")
                                    .font(.footnote.weight(.medium).monospacedDigit())
                                    .foregroundStyle(
                                        zone.completedCount == zone.slots.count
                                            ? ReonicTheme.Colors.success
                                            : ReonicTheme.Colors.textSecondary
                                    )
                            }
                        }
                    }
                }
            }

            if !viewModel.audioNotes.isEmpty {
                Section("Voice Notes (\(viewModel.audioNotes.count))") {
                    ForEach(viewModel.audioNotes) { note in
                        Button {
                            viewModel.inspectingAudioNote = note
                        } label: {
                            HStack(spacing: 12) {
                                Image(systemName: "waveform.circle.fill")
                                    .font(.title2)
                                    .foregroundStyle(ReonicTheme.Colors.primaryBlue)

                                VStack(alignment: .leading, spacing: 3) {
                                    HStack(spacing: 6) {
                                        Text(formattedAudioDuration(note.durationSeconds))
                                            .font(.subheadline.weight(.semibold).monospacedDigit())
                                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                        Text("·")
                                            .foregroundStyle(ReonicTheme.Colors.textTertiary)
                                        Text(note.capturedAt.formatted(date: .omitted, time: .shortened))
                                            .font(.caption)
                                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                        Spacer()
                                        if note.syncState == .synced {
                                            Text("Synced")
                                                .font(.caption2.weight(.medium))
                                                .foregroundStyle(ReonicTheme.Colors.success)
                                        }
                                    }

                                    Text(note.transcriptPreview ?? "Tap to listen or edit note")
                                        .font(.caption)
                                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                        .lineLimit(2)
                                }

                                Image(systemName: "chevron.right")
                                    .font(.caption.weight(.semibold))
                                    .foregroundStyle(ReonicTheme.Colors.textTertiary)
                            }
                            .padding(.vertical, 2)
                        }
                        .buttonStyle(.plain)
                        .swipeActions(edge: .trailing, allowsFullSwipe: true) {
                            Button(role: .destructive) {
                                Task { await viewModel.deleteAudioNote(noteId: note.id) }
                            } label: {
                                Label("Delete", systemImage: "trash")
                            }
                        }
                    }
                }
            }

            if showBottomSubmitButton {
                Section {
                    ReonicPrimaryButton(
                        title: "Verify & Review Readiness",
                        systemImage: "checkmark.shield.fill",
                        isDisabled: !viewModel.canSubmit,
                        action: onSubmitAudit
                    )
                    .accessibilityIdentifier("checklist.verify")
                    .listRowInsets(EdgeInsets(top: 4, leading: 0, bottom: 4, trailing: 0))
                    .listRowBackground(Color.clear)
                }
            }
        }
        .listStyle(.insetGrouped)
        .sheet(item: $editingSlot) { slot in
            ChecklistItemDetailSheet(
                visitId: viewModel.visitId,
                slot: currentSlot(for: slot.id) ?? slot,
                localPhotos: viewModel.capturedPhotos.filter { $0.slotId == slot.id },
                apiClient: apiClient,
                onSaveChoice: { choice in
                    Task { await viewModel.updateChoice(slotId: slot.id, choice: choice) }
                },
                onSaveText: { text in
                    Task { await viewModel.updateText(slotId: slot.id, text: text) }
                },
                onSaveNumber: { number in
                    Task { await viewModel.updateNumber(slotId: slot.id, value: number) }
                },
                onSkip: { reason in
                    Task { await viewModel.skipSlot(slotId: slot.id, reason: reason) }
                },
                onTakePhoto: {
                    editingSlot = nil
                    if let onRequestCameraForSlot {
                        onRequestCameraForSlot(slot)
                    } else {
                        viewModel.activeSlotForCamera = slot
                    }
                }
            )
        }
        .onAppear {
            if let focusSlotId,
               let target = viewModel.checklist.allSlots.first(where: { $0.id == focusSlotId }) {
                editingSlot = target
            }
        }
    }

    private func currentSlot(for id: String) -> ChecklistSlot? {
        viewModel.checklist.allSlots.first(where: { $0.id == id })
    }

    private func formattedAudioDuration(_ seconds: TimeInterval) -> String {
        let total = max(0, Int(seconds.rounded()))
        return String(format: "%d:%02d", total / 60, total % 60)
    }
}

// MARK: - Clean Scannable Checklist Row (Minimal Primary + Secondary Info, Zero Pill Spam)

private struct ScannableChecklistRow: View {
    let slot: ChecklistSlot
    let localPhotoCount: Int

    var body: some View {
        HStack(alignment: .center, spacing: 12) {
            Image(systemName: statusIcon)
                .font(.title3)
                .foregroundStyle(statusColor)
                .frame(width: 24)

            VStack(alignment: .leading, spacing: 3) {
                Text(slot.title)
                    .font(.body)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(2)

                if let secondary = secondaryLabel {
                    Text(secondary)
                        .font(.subheadline)
                        .foregroundStyle(secondaryColor)
                        .lineLimit(1)
                }

                if let category = photoCategory {
                    ReonicCategoryBadge(category)
                        .padding(.top, 2)
                }
            }

            Spacer(minLength: 8)

            HStack(spacing: 6) {
                if slot.lockedByUser {
                    Image(systemName: "lock.fill")
                        .font(.caption2)
                        .foregroundStyle(ReonicTheme.Colors.textTertiary)
                } else if let source = slot.evidenceSourceType {
                    Image(systemName: source.contains("photo") ? "photo" : "quote.bubble")
                        .font(.caption)
                        .foregroundStyle(ReonicTheme.Colors.primaryBlue.opacity(0.8))
                }

                Image(systemName: "chevron.right")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textTertiary)
            }
        }
        .padding(.vertical, 4)
        .contentShape(Rectangle())
    }

    /// Only photo steps with a real equipment target get a badge, so the list stays calm.
    private var photoCategory: ReonicCategory? {
        guard slot.kind == .photo, let target = slot.targetCategory, target != .other else { return nil }
        return ReonicCategory(equipment: target)
    }

    private var statusIcon: String {
        if slot.hasConflict || slot.hasHazard {
            return "exclamationmark.triangle.fill"
        }
        switch slot.status {
        case .verified, .captured:
            return "checkmark.circle.fill"
        case .retakeNeeded:
            return "arrow.clockwise.circle.fill"
        case .skipped:
            return "minus.circle.fill"
        case .pending:
            return slot.kind == .photo ? "camera.circle" : "circle"
        }
    }

    private var statusColor: Color {
        if slot.hasHazard { return ReonicTheme.Colors.danger }
        if slot.hasConflict || slot.status == .retakeNeeded { return ReonicTheme.Colors.warning }
        switch slot.status {
        case .verified, .captured: return ReonicTheme.Colors.success
        case .skipped: return ReonicTheme.Colors.textTertiary
        case .pending: return slot.required ? ReonicTheme.Colors.primaryBlue.opacity(0.75) : ReonicTheme.Colors.textTertiary
        case .retakeNeeded: return ReonicTheme.Colors.warning
        }
    }

    private var secondaryLabel: String? {
        if slot.hasConflict {
            return "Conflict — tap to confirm"
        }
        if slot.hasHazard {
            return "Safety hazard flagged — tap to inspect"
        }
        if slot.status == .retakeNeeded {
            return "Retake recommended"
        }
        if slot.kind == .photo {
            let total = Set(slot.remoteAttachmentIds + slot.capturedPhotoIds).count + (localPhotoCount > 0 && slot.capturedPhotoIds.isEmpty ? localPhotoCount : 0)
            if total > 0 {
                return total == 1 ? "1 photo attached" : "\(total) photos attached"
            }
        }
        if let summary = slot.displayAnswerSummary {
            return summary
        }
        return slot.required ? "Required" : nil
    }

    private var secondaryColor: Color {
        if slot.hasHazard { return ReonicTheme.Colors.danger }
        if slot.hasConflict || slot.status == .retakeNeeded { return ReonicTheme.Colors.warning }
        if slot.displayAnswerSummary == nil && slot.required {
            return ReonicTheme.Colors.warning
        }
        return ReonicTheme.Colors.textSecondary
    }
}

// MARK: - Focused Item Detail, Evidence & Edit Sheet

struct ChecklistItemDetailSheet: View {
    let visitId: String
    let slot: ChecklistSlot
    let localPhotos: [CapturedPhoto]
    let apiClient: APIClient?
    let onSaveChoice: (String) -> Void
    let onSaveText: (String) -> Void
    let onSaveNumber: (Double?) -> Void
    let onSkip: (String) -> Void
    let onTakePhoto: () -> Void

    @Environment(\.dismiss) private var dismiss
    @State private var textInput: String = ""
    @State private var numberInput: String = ""
    @State private var showSkipReasons = false
    @FocusState private var isFieldFocused: Bool

    var body: some View {
        NavigationStack {
            Form {
                if slot.prompt != slot.title && !slot.prompt.isEmpty {
                    Section("Guidance") {
                        Text(slot.prompt)
                            .font(.subheadline)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }

                if slot.hasConflict || slot.hasHazard || slot.status == .retakeNeeded {
                    Section("Review Alert") {
                        HStack(alignment: .top, spacing: 10) {
                            Image(systemName: slot.hasHazard ? "exclamationmark.octagon.fill" : "exclamationmark.triangle.fill")
                                .foregroundStyle(slot.hasHazard ? ReonicTheme.Colors.danger : ReonicTheme.Colors.warning)
                            VStack(alignment: .leading, spacing: 4) {
                                Text(slot.hasHazard ? "Safety hazard detected" : slot.hasConflict ? "Conflicting evidence detected" : "Photo quality issue")
                                    .font(.subheadline.weight(.semibold))
                                Text("Confirm the accurate value below or capture a clearer photo.")
                                    .font(.footnote)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            }
                        }
                    }
                }

                if slot.evidenceSummary != nil || slot.evidencePhotoId != nil {
                    Section("Evidence") {
                        if let photoId = slot.evidencePhotoId {
                            AuthedRemoteImage(visitId: visitId, photoId: photoId, apiClient: apiClient, contentMode: .fit)
                                .frame(maxWidth: .infinity)
                                .frame(height: 190)
                                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                        }
                        if let summary = slot.evidenceSummary {
                            Text(summary)
                                .font(.subheadline)
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        }
                        HStack {
                            if let src = slot.evidenceSourceType {
                                Label(src.replacingOccurrences(of: "_", with: " ").capitalized, systemImage: src.contains("photo") ? "photo" : "quote.bubble")
                                    .font(.caption)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            }
                            Spacer()
                            if let conf = slot.confidence {
                                Text("\(Int((conf * 100).rounded()))% confidence")
                                    .font(.caption.monospacedDigit())
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            }
                        }
                    }
                }

                answerSection

                Section {
                    Button {
                        showSkipReasons = true
                    } label: {
                        Label("Mark Not Applicable", systemImage: "minus.circle")
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }
            }
            .navigationTitle(slot.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close") { dismiss() }
                }
                if slot.kind == .freetext || slot.kind == .number {
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Save") {
                            saveFieldAndDismiss()
                        }
                        .fontWeight(.semibold)
                    }
                }
                ToolbarItemGroup(placement: .keyboard) {
                    Spacer()
                    Button("Done") {
                        isFieldFocused = false
                    }
                }
            }
            .confirmationDialog("Why is this not applicable?", isPresented: $showSkipReasons, titleVisibility: .visible) {
                Button("Area locked or inaccessible") {
                    onSkip("Area locked or inaccessible")
                    dismiss()
                }
                Button("Not installed at this property") {
                    onSkip("Not installed at this property")
                    dismiss()
                }
                Button("Homeowner will provide later") {
                    onSkip("Homeowner will provide later")
                    dismiss()
                }
                Button("Cancel", role: .cancel) {}
            }
            .onAppear {
                textInput = slot.textAnswer ?? ""
                if let num = slot.numericAnswer {
                    numberInput = num.truncatingRemainder(dividingBy: 1) == 0 ? String(Int(num)) : String(num)
                }
            }
        }
    }

    @ViewBuilder
    private var answerSection: some View {
        switch slot.kind {
        case .choice:
            Section("Select Option") {
                if slot.choices.isEmpty {
                    TextField("Enter value", text: $textInput)
                        .focused($isFieldFocused)
                } else {
                    ForEach(slot.choices, id: \.self) { choice in
                        let isSelected = slot.selectedChoice == choice
                        Button {
                            onSaveChoice(choice)
                            dismiss()
                        } label: {
                            HStack {
                                Text(choice)
                                    .font(.body)
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                Spacer()
                                if isSelected {
                                    Image(systemName: "checkmark")
                                        .font(.body.weight(.semibold))
                                        .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                                }
                            }
                            .padding(.vertical, 4)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                }
            }

        case .number:
            Section("Measurement") {
                HStack {
                    TextField("Enter number", text: $numberInput)
                        .keyboardType(.decimalPad)
                        .focused($isFieldFocused)
                    if let unit = slot.unit {
                        Text(unit)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }
            }

        case .freetext, .audio:
            Section("Answer / Notes") {
                TextField("Type details...", text: $textInput, axis: .vertical)
                    .lineLimit(3...8)
                    .focused($isFieldFocused)
            }

        case .photo:
            Section("Photos") {
                if !localPhotos.isEmpty || !slot.remoteAttachmentIds.isEmpty {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 10) {
                            ForEach(localPhotos) { photo in
                                LocalPhotoImage(url: photo.resolvedFileURL)
                                    .frame(width: 110, height: 110)
                                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                            }
                            ForEach(slot.remoteAttachmentIds, id: \.self) { remoteId in
                                AuthedRemoteImage(visitId: visitId, photoId: remoteId, apiClient: apiClient)
                                    .frame(width: 110, height: 110)
                                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }

                Button(action: onTakePhoto) {
                    Label(
                        (localPhotos.isEmpty && slot.remoteAttachmentIds.isEmpty) ? "Take Photo" : "Add Another Photo",
                        systemImage: "camera.fill"
                    )
                    .font(.body.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.primaryBlue)
                }
            }
        }
    }

    private func saveFieldAndDismiss() {
        if slot.kind == .number {
            let normalized = numberInput.replacingOccurrences(of: ",", with: ".")
            onSaveNumber(Double(normalized))
        } else {
            onSaveText(textInput)
        }
        dismiss()
    }
}
