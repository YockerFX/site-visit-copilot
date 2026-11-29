import SwiftUI

/// Order in which the guided flow walks Uwe through the photo motifs.
enum GuidedCaptureOrder {
    static func photoSlots(in checklist: AuditChecklist) -> [ChecklistSlot] {
        checklist.zones
            .sorted { $0.order < $1.order }
            .flatMap(\.slots)
            .filter { $0.kind == .photo }
    }

    /// Next slot after `currentId` that still needs a photo; earlier gaps are surfaced by the zone check instead.
    static func nextSlotId(after currentId: String?, in slots: [ChecklistSlot]) -> String? {
        let startIndex = currentId.flatMap { id in slots.firstIndex(where: { $0.id == id }) }.map { $0 + 1 } ?? 0
        guard startIndex < slots.count else { return nil }
        return slots[startIndex...].first(where: { $0.status == .pending || $0.status == .retakeNeeded })?.id
    }
}

private struct ZoneWarning: Identifiable {
    let zone: ChecklistZone
    let missingTitles: [String]
    let nextSlotId: String?

    var id: String { zone.id }
}

struct GuidedCaptureView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let focusSlotId: String?
    let onShowAllItems: () -> Void
    let onSubmitAudit: () -> Void

    @State private var currentSlotId: String?
    @State private var hasStarted = false
    @State private var lastSavedTitle: String?
    @State private var zoneWarning: ZoneWarning?
    @State private var isCapturing = false

    private var photoSlots: [ChecklistSlot] {
        GuidedCaptureOrder.photoSlots(in: viewModel.checklist)
    }

    private var currentSlot: ChecklistSlot? {
        photoSlots.first(where: { $0.id == currentSlotId })
    }

    var body: some View {
        VStack(spacing: 0) {
            if let slot = currentSlot {
                motifHeader(slot)
                cameraSurface
                controlDeck(slot)
            } else if hasStarted {
                finishedContent
            } else {
                Spacer()
            }
        }
        .background(ReonicTheme.Colors.canvas)
        .onAppear(perform: startIfNeeded)
        .onChange(of: photoSlots.count) {
            // The persisted checklist can arrive after first render.
            if currentSlotId == nil {
                currentSlotId = GuidedCaptureOrder.nextSlotId(after: nil, in: photoSlots)
            }
        }
        .sheet(item: $zoneWarning) { warning in
            ZoneCheckSheet(
                zoneTitle: warning.zone.title,
                missingTitles: warning.missingTitles,
                onGoBack: { goBack(to: warning) },
                onContinue: {
                    zoneWarning = nil
                    currentSlotId = warning.nextSlotId
                }
            )
            .presentationDetents([.medium, .large])
        }
    }

    private func motifHeader(_ slot: ChecklistSlot) -> some View {
        let index = (photoSlots.firstIndex(where: { $0.id == slot.id }) ?? 0) + 1
        let zoneTitle = viewModel.checklist.zones.first(where: { $0.id == slot.zoneId })?.title ?? ""
        let isDone = slot.status == .captured || slot.status == .verified
        return VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text(zoneTitle)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                Spacer()
                Text("\(index) of \(photoSlots.count)")
                    .font(.headline.weight(.bold))
                    .foregroundStyle(ReonicTheme.Colors.ink)
                    .accessibilityLabel("Photo \(index) of \(photoSlots.count)")
                    .accessibilityIdentifier("capture.progress")
            }
            Text("Now: \(slot.title)")
                .accessibilityIdentifier("capture.slotTitle")
                .font(.largeTitle.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.ink)
                .fixedSize(horizontal: false, vertical: true)
            Text(slot.prompt)
                .font(.body)
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
            if isDone {
                Label("Photo saved", systemImage: "checkmark.circle.fill")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.success)
            } else if let lastSavedTitle {
                Label("Saved: \(lastSavedTitle)", systemImage: "checkmark.circle.fill")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.success)
            }
            if let error = viewModel.activeErrorMessage {
                Text(error)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.danger)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(ReonicTheme.Colors.card, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .padding(12)
    }

    @ViewBuilder
    private var cameraSurface: some View {
        ZStack {
            if let session = viewModel.cameraService.previewSession {
                CameraPreviewLayerView(session: session)
            } else {
                Color(hex: 0x0F172A)
                Image(systemName: viewModel.cameraAuthorizationDenied ? "camera.fill.badge.ellipsis" : "camera.viewfinder")
                    .font(.system(size: 52))
                    .foregroundStyle(.white.opacity(0.8))
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        .padding(.horizontal, 12)
    }

    private func controlDeck(_ slot: ChecklistSlot) -> some View {
        VStack(spacing: 12) {
            if viewModel.isRecordingAudio {
                HStack(spacing: 10) {
                    Circle()
                        .fill(ReonicTheme.Colors.danger)
                        .frame(width: 10, height: 10)
                    Text("Listening — tap Stop when done")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Spacer()
                    Text(String(format: "%.0fs", viewModel.audioDurationSeconds))
                        .font(.subheadline.monospacedDigit().weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.danger)
                }
                .padding(14)
        .background(ReonicTheme.Colors.card, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
            } else if let notice = viewModel.audioTranscriptionNotice {
                Text(notice)
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }

            HStack(alignment: .center, spacing: 16) {
                Button {
                    advance(from: slot.id)
                } label: {
                    VStack(spacing: 4) {
                        Image(systemName: "forward.fill")
                            .font(.title2.weight(.bold))
                        Text(slot.status == .pending || slot.status == .retakeNeeded ? "Skip" : "Next")
                            .font(.subheadline.weight(.bold))
                    }
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .frame(width: 80, height: 72)
                    .background(RoundedRectangle(cornerRadius: 16, style: .continuous).fill(ReonicTheme.Colors.neutralTint))
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("capture.skip")

                Button {
                    shoot(slot)
                } label: {
                    ZStack {
                        Circle()
                            .stroke(ReonicTheme.Colors.ink, lineWidth: 5)
                            .frame(width: 92, height: 92)
                        Circle()
                            .fill(isCapturing ? ReonicTheme.Colors.textSecondary : ReonicTheme.Colors.primaryBlue)
                            .frame(width: 76, height: 76)
                        Image(systemName: "camera.fill")
                            .font(.title.weight(.bold))
                            .foregroundStyle(.white)
                    }
                }
                .buttonStyle(.plain)
                .disabled(isCapturing)
                .accessibilityLabel("Take photo of \(slot.title)")
                .accessibilityIdentifier("capture.shutter")

                Button {
                    Task { await viewModel.toggleAudioRecording(zoneId: slot.zoneId, slotId: slot.id) }
                } label: {
                    VStack(spacing: 4) {
                        Image(systemName: viewModel.isRecordingAudio ? "stop.circle.fill" : "mic.fill")
                            .font(.title2.weight(.bold))
                        Text(viewModel.isRecordingAudio ? "Stop" : "Speak")
                            .font(.subheadline.weight(.bold))
                    }
                    .foregroundStyle(viewModel.isRecordingAudio ? .white : ReonicTheme.Colors.textPrimary)
                    .frame(width: 80, height: 72)
                    .background(
                        RoundedRectangle(cornerRadius: 16, style: .continuous)
                            .fill(viewModel.isRecordingAudio ? ReonicTheme.Colors.danger : ReonicTheme.Colors.neutralTint)
                    )
                }
                .buttonStyle(.plain)
                .accessibilityLabel(viewModel.isRecordingAudio ? "Stop voice note" : "Record voice note")
                .accessibilityIdentifier("capture.speak")
            }

            Button("Finish visit") { onSubmitAudit() }
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                .frame(minHeight: 44)
                .disabled(!viewModel.canSubmit)
                .accessibilityIdentifier("capture.finish")
        }
        .padding(.horizontal, 16)
        .padding(.top, 12)
        .padding(.bottom, 8)
    }

    private var finishedContent: some View {
        VStack(spacing: 16) {
            Spacer()
            Image(systemName: "checkmark.seal.fill")
                .font(.system(size: 64))
                .foregroundStyle(ReonicTheme.Colors.success)
            Text("All photos done")
                .accessibilityIdentifier("capture.allDone")
                .font(.largeTitle.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.ink)
            Text("\(viewModel.checklist.completedRequiredCount) of \(viewModel.checklist.totalRequiredCount) required items filled")
                .font(.body)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)
            Spacer()
            ReonicPrimaryButton(title: "Finish visit", systemImage: "checkmark.circle.fill", isDisabled: !viewModel.canSubmit) {
                onSubmitAudit()
            }
            .accessibilityIdentifier("capture.allDone.finish")
            ReonicSecondaryButton(title: "All items", systemImage: "list.bullet") {
                onShowAllItems()
            }
            .accessibilityIdentifier("capture.allDone.allItems")
        }
        .padding(16)
    }

    private func startIfNeeded() {
        guard !hasStarted else { return }
        hasStarted = true
        if let focusSlotId, photoSlots.contains(where: { $0.id == focusSlotId }) {
            currentSlotId = focusSlotId
        } else {
            currentSlotId = GuidedCaptureOrder.nextSlotId(after: nil, in: photoSlots)
        }
        #if DEBUG
        // HACK: screenshot hook so the zone-check sheet can be captured headless.
        if ProcessInfo.processInfo.environment["SITEVISIT_DEBUG_SCREEN"] == "zonecheck" {
            for _ in photoSlots where zoneWarning == nil && currentSlotId != nil {
                advance(from: currentSlotId)
            }
        }
        #endif
    }

    private func shoot(_ slot: ChecklistSlot) {
        isCapturing = true
        Task {
            let saved = await viewModel.captureIntoSlot(slotId: slot.id)
            isCapturing = false
            if saved {
                lastSavedTitle = slot.title
                advance(from: slot.id)
            }
        }
    }

    private func advance(from slotId: String?) {
        let slots = photoSlots
        let nextId = GuidedCaptureOrder.nextSlotId(after: slotId, in: slots)
        let fromZoneId = slots.first(where: { $0.id == slotId })?.zoneId
        let toZoneId = slots.first(where: { $0.id == nextId })?.zoneId

        if let fromZoneId, fromZoneId != toZoneId,
           let zone = viewModel.checklist.zones.first(where: { $0.id == fromZoneId }) {
            let missing = ZoneCheck.zoneCheck(zone: zone, captured: ZoneCheck.completedSlotIds(in: viewModel.checklist))
            if !missing.isEmpty {
                zoneWarning = ZoneWarning(zone: zone, missingTitles: missing, nextSlotId: nextId)
                return
            }
        }
        currentSlotId = nextId
    }

    private func goBack(to warning: ZoneWarning) {
        zoneWarning = nil
        let done = ZoneCheck.completedSlotIds(in: viewModel.checklist)
        if let missingPhoto = warning.zone.slots.first(where: { $0.kind == .photo && $0.required && !done.contains($0.id) }) {
            currentSlotId = missingPhoto.id
        } else {
            // Only non-photo answers are missing; those live in the full item list.
            onShowAllItems()
        }
    }
}

private struct ZoneCheckSheet: View {
    let zoneTitle: String
    let missingTitles: [String]
    let onGoBack: () -> Void
    let onContinue: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Before you leave \(zoneTitle): still missing")
                .accessibilityIdentifier("zoneCheck.title")
                .font(.title2.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.ink)
                .fixedSize(horizontal: false, vertical: true)

            VStack(alignment: .leading, spacing: 10) {
                ForEach(missingTitles, id: \.self) { title in
                    Label(title, systemImage: "exclamationmark.circle.fill")
                        .font(.headline)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(14)
        .background(ReonicTheme.Colors.card, in: RoundedRectangle(cornerRadius: 14, style: .continuous))

            Spacer(minLength: 0)

            ReonicPrimaryButton(title: "Go back", systemImage: "arrow.uturn.backward", action: onGoBack)
                .accessibilityIdentifier("zoneCheck.goBack")
            ReonicSecondaryButton(title: "Continue anyway", systemImage: "arrow.right", action: onContinue)
                .accessibilityIdentifier("zoneCheck.continue")
        }
        .padding(20)
        .background(ReonicTheme.Colors.canvas)
        .interactiveDismissDisabled()
    }
}
