import SwiftUI
import UIKit

/// Full-screen camera for one photo step: live preview, one status line, a big shutter and an Auto/Manual switch.
/// A taken photo (by hand or automatic) goes to `GuidedCameraReviewView` before anything is saved.
struct GuidedCameraView: View {
    let slot: ChecklistSlot
    @Bindable var viewModel: AuditSessionViewModel

    @Environment(\.dismiss) private var dismiss
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var flashOpacity: Double = 0
    /// Keeps the review on screen while "Use photo" saves, so the live camera never flickers back.
    @State private var savingReview: CameraReview?

    var body: some View {
        ZStack {
            if let review = viewModel.cameraReview ?? savingReview {
                GuidedCameraReviewView(
                    review: review,
                    stepTitle: reviewStepTitle(for: review),
                    isSaving: savingReview != nil,
                    onUse: { save(review, keepAnyway: false) },
                    onKeepAnyway: { save(review, keepAnyway: true) },
                    onRetake: { viewModel.retakeFromCameraReview() }
                )
            } else {
                liveCamera
            }

            Color.white
                .opacity(flashOpacity)
                .ignoresSafeArea()
                .allowsHitTesting(false)
                .accessibilityHidden(true)
        }
        .task {
            await viewModel.cameraDidAppear()
        }
        .onDisappear {
            viewModel.cameraDidClose()
        }
        .onChange(of: viewModel.cameraCaptureCount) { _, _ in
            playCaptureFlash()
        }
    }

    private func save(_ review: CameraReview, keepAnyway: Bool) {
        guard savingReview == nil else { return }
        savingReview = review
        Task {
            await viewModel.acceptCameraReview(keepAnyway: keepAnyway)
            close()
        }
    }

    private func close() {
        viewModel.activeSlotForCamera = nil
        dismiss()
    }

    private func reviewStepTitle(for review: CameraReview) -> String? {
        guard let id = review.slotId,
              let target = viewModel.checklist.allSlots.first(where: { $0.id == id }) else {
            return nil
        }
        return target.displayTitle
    }

    /// A quick white flash (about 150 ms). Skipped when Reduce Motion is on.
    private func playCaptureFlash() {
        guard !reduceMotion else { return }
        flashOpacity = 0.85
        Task { @MainActor in
            try? await Task.sleep(for: .milliseconds(30))
            withAnimation(.easeOut(duration: 0.12)) {
                flashOpacity = 0
            }
        }
    }

    // MARK: - Live camera

    private var status: CameraStatus {
        CameraStatusMapper.status(
            aiState: viewModel.aiState,
            autoSnapEnabled: viewModel.autoSnapEnabled,
            autoSnapAvailable: viewModel.isAutoSnapAvailable,
            cameraDenied: viewModel.cameraAuthorizationDenied,
            pointPhrase: CameraStatusMapper.pointPhrase(for: slot)
        )
    }

    private var liveCamera: some View {
        ZStack {
            cameraSurface
                .ignoresSafeArea()

            FramingGuideShape()
                .stroke(Color.white.opacity(0.7), style: StrokeStyle(lineWidth: 3, lineCap: .round, lineJoin: .round))
                .padding(.horizontal, 36)
                .padding(.vertical, 190)
                .accessibilityHidden(true)

            VStack(spacing: ReonicTheme.Spacing.sm) {
                topBar
                instructionCard
                Spacer(minLength: 0)
                statusLine
            }
            .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
            .padding(.top, ReonicTheme.Spacing.xs)
            .padding(.bottom, ReonicTheme.Spacing.md)
        }
        .background(ReonicTheme.Colors.ink)
        .safeAreaInset(edge: .bottom, spacing: 0) {
            controlDeck
        }
        .onChange(of: status.text) { _, newText in
            AccessibilityNotification.Announcement(newText).post()
        }
    }

    @ViewBuilder
    private var cameraSurface: some View {
        if let session = viewModel.cameraService.previewSession {
            CameraPreviewLayerView(session: session)
        } else {
            ZStack {
                ReonicTheme.Colors.ink
                VStack(spacing: ReonicTheme.Spacing.sm) {
                    Image(systemName: viewModel.cameraAuthorizationDenied ? "video.slash.fill" : "camera.viewfinder")
                        .font(.system(size: 48, weight: .regular))
                        .foregroundStyle(Color.white.opacity(0.75))
                        .accessibilityHidden(true)
                    Text(viewModel.cameraAuthorizationDenied ? "Camera is off" : "Camera preview")
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(Color.white)
                    #if targetEnvironment(simulator)
                    Button {
                        viewModel.simulateAutoSnapForReview(slot: slot)
                    } label: {
                        Label("Simulate auto-snap", systemImage: "sparkles")
                            .font(ReonicTheme.Typography.bodyStrong)
                            .foregroundStyle(ReonicTheme.Colors.ink)
                            .padding(.horizontal, ReonicTheme.Spacing.lg)
                            .frame(minHeight: ReonicTheme.Metrics.minTouchTarget + 4)
                            .background(Capsule().fill(Color.white))
                    }
                    .buttonStyle(.reonicPressable)
                    .padding(.top, ReonicTheme.Spacing.xs)
                    #endif
                }
            }
        }
    }

    private var topBar: some View {
        HStack {
            Button {
                close()
            } label: {
                HStack(spacing: ReonicTheme.Spacing.xxs) {
                    Image(systemName: "xmark")
                        .font(.body.weight(.semibold))
                        .accessibilityHidden(true)
                    Text("Close")
                        .font(ReonicTheme.Typography.bodyStrong)
                }
                .foregroundStyle(Color.white)
                .padding(.horizontal, ReonicTheme.Spacing.md)
                .frame(minHeight: ReonicTheme.Metrics.minTouchTarget + 4)
                .background(Capsule().fill(Color.black.opacity(0.7)))
            }
            .buttonStyle(.reonicPressable)
            .accessibilityLabel("Close camera")
            Spacer()
        }
    }

    private var instructionCard: some View {
        VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xxs) {
            Text(slot.displayTitle)
                .font(ReonicTheme.Typography.title)
                .foregroundStyle(Color.white)
                .accessibilityAddTraits(.isHeader)
            Text(slot.prompt)
                .font(ReonicTheme.Typography.caption)
                .foregroundStyle(Color.white.opacity(0.92))
                .lineLimit(2)
        }
        .fixedSize(horizontal: false, vertical: true)
        .padding(ReonicTheme.Spacing.sm)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(
            RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                .fill(Color.black.opacity(0.7))
        )
        .accessibilityElement(children: .combine)
    }

    @ViewBuilder
    private var statusLine: some View {
        VStack(spacing: ReonicTheme.Spacing.xs) {
            if let message = viewModel.cameraStatusErrorMessage {
                statusCapsule(text: message, systemImage: "exclamationmark.triangle.fill")
            }
            if status.isRetryable {
                Button {
                    Task { await viewModel.retryCameraAfterFailure() }
                } label: {
                    statusCapsule(text: status.text, systemImage: status.systemImage)
                }
                .buttonStyle(.reonicPressable)
                .accessibilityHint("Restarts the camera")
            } else {
                statusCapsule(text: status.text, systemImage: status.systemImage)
            }
        }
    }

    private func statusCapsule(text: String, systemImage: String) -> some View {
        HStack(spacing: ReonicTheme.Spacing.xs) {
            Image(systemName: systemImage)
                .font(.body.weight(.semibold))
                .accessibilityHidden(true)
            Text(text)
                .font(ReonicTheme.Typography.bodyStrong)
                .multilineTextAlignment(.leading)
                .fixedSize(horizontal: false, vertical: true)
        }
        .foregroundStyle(Color.white)
        .padding(.horizontal, ReonicTheme.Spacing.md)
        .padding(.vertical, ReonicTheme.Spacing.xs)
        .frame(minHeight: ReonicTheme.Metrics.minTouchTarget)
        .background(Capsule().fill(Color.black.opacity(0.75)))
        .accessibilityElement(children: .combine)
    }

    // MARK: - Controls

    private var controlDeck: some View {
        HStack {
            autoPill
                .frame(maxWidth: .infinity, alignment: .leading)
            shutterButton
            torchButton
                .frame(maxWidth: .infinity, alignment: .trailing)
        }
        .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
        .padding(.top, ReonicTheme.Spacing.sm)
        .padding(.bottom, ReonicTheme.Spacing.xs)
        .frame(maxWidth: .infinity)
        .background(ReonicTheme.Colors.ink.ignoresSafeArea(edges: .bottom))
    }

    private var autoIsOn: Bool {
        viewModel.autoSnapEnabled && viewModel.isAutoSnapAvailable
    }

    private var autoPill: some View {
        Button {
            viewModel.toggleAutoSnap()
        } label: {
            HStack(spacing: ReonicTheme.Spacing.xxs) {
                Image(systemName: autoIsOn ? "sparkles" : "hand.tap.fill")
                    .font(.body.weight(.semibold))
                    .accessibilityHidden(true)
                Text(autoIsOn ? "Auto" : "Manual")
                    .font(ReonicTheme.Typography.bodyStrong)
            }
            .foregroundStyle(autoIsOn ? ReonicTheme.Colors.ink : Color.white)
            .padding(.horizontal, ReonicTheme.Spacing.md)
            .frame(minHeight: ReonicTheme.Metrics.minTouchTarget + 4)
            .background(Capsule().fill(autoIsOn ? Color.white : Color.white.opacity(0.18)))
            .overlay(Capsule().stroke(Color.white.opacity(autoIsOn ? 0 : 0.6), lineWidth: 1.5))
        }
        .buttonStyle(.reonicPressable)
        .disabled(!viewModel.isAutoSnapAvailable)
        .accessibilityLabel(
            viewModel.isAutoSnapAvailable
                ? (autoIsOn ? "Automatic photo: on" : "Automatic photo: off")
                : "Automatic photo: not available"
        )
        .accessibilityHint("Turns automatic photos on or off")
    }

    private var shutterButton: some View {
        Button {
            Task { await viewModel.captureForReview(slotId: slot.id) }
        } label: {
            ZStack {
                Circle()
                    .stroke(Color.white, lineWidth: 4)
                    .frame(width: 72, height: 72)
                Circle()
                    .fill(Color.white)
                    .frame(width: 58, height: 58)
            }
            .frame(width: 76, height: 76)
            .contentShape(Circle())
        }
        .buttonStyle(.reonicPressable)
        .accessibilityLabel("Take photo")
        .accessibilityHint("Takes a photo now")
    }

    private var torchButton: some View {
        Button {
            viewModel.toggleTorch()
        } label: {
            Image(systemName: viewModel.isTorchEnabled ? "flashlight.on.fill" : "flashlight.off.fill")
                .font(.title3.weight(.semibold))
                .foregroundStyle(viewModel.isTorchEnabled ? ReonicTheme.Colors.ink : Color.white)
                .frame(width: ReonicTheme.Metrics.minTouchTarget + 4, height: ReonicTheme.Metrics.minTouchTarget + 4)
                .background(Circle().fill(viewModel.isTorchEnabled ? Color.white : Color.white.opacity(0.18)))
        }
        .buttonStyle(.reonicPressable)
        .accessibilityLabel(viewModel.isTorchEnabled ? "Turn flashlight off" : "Turn flashlight on")
    }
}

/// Four rounded corner marks, not a full frame, so the picture stays visible.
struct FramingGuideShape: Shape {
    var cornerRadius: CGFloat = 22
    var armLength: CGFloat = 40

    func path(in rect: CGRect) -> Path {
        var path = Path()
        let r = cornerRadius
        let a = armLength

        path.move(to: CGPoint(x: rect.minX, y: rect.minY + a))
        path.addLine(to: CGPoint(x: rect.minX, y: rect.minY + r))
        path.addQuadCurve(to: CGPoint(x: rect.minX + r, y: rect.minY), control: CGPoint(x: rect.minX, y: rect.minY))
        path.addLine(to: CGPoint(x: rect.minX + a, y: rect.minY))

        path.move(to: CGPoint(x: rect.maxX - a, y: rect.minY))
        path.addLine(to: CGPoint(x: rect.maxX - r, y: rect.minY))
        path.addQuadCurve(to: CGPoint(x: rect.maxX, y: rect.minY + r), control: CGPoint(x: rect.maxX, y: rect.minY))
        path.addLine(to: CGPoint(x: rect.maxX, y: rect.minY + a))

        path.move(to: CGPoint(x: rect.maxX, y: rect.maxY - a))
        path.addLine(to: CGPoint(x: rect.maxX, y: rect.maxY - r))
        path.addQuadCurve(to: CGPoint(x: rect.maxX - r, y: rect.maxY), control: CGPoint(x: rect.maxX, y: rect.maxY))
        path.addLine(to: CGPoint(x: rect.maxX - a, y: rect.maxY))

        path.move(to: CGPoint(x: rect.minX + a, y: rect.maxY))
        path.addLine(to: CGPoint(x: rect.minX + r, y: rect.maxY))
        path.addQuadCurve(to: CGPoint(x: rect.minX, y: rect.maxY - r), control: CGPoint(x: rect.minX, y: rect.maxY))
        path.addLine(to: CGPoint(x: rect.minX, y: rect.maxY - a))

        return path
    }
}

/// Shown after every photo: the picture, a plain-words quality result, the category and quick facts.
struct GuidedCameraReviewView: View {
    let review: CameraReview
    var stepTitle: String?
    var isSaving = false
    let onUse: () -> Void
    let onKeepAnyway: () -> Void
    let onRetake: () -> Void

    private var category: EquipmentCategory? {
        guard let category = review.category, category != .other else { return nil }
        return category
    }

    var body: some View {
        VStack(spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: ReonicTheme.Spacing.md) {
                    Text("Check the photo")
                        .reonicHeadline()
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .accessibilityAddTraits(.isHeader)

                    photo

                    qualityRow

                    if category != nil || stepTitle != nil {
                        VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
                            if let category {
                                ReonicCategoryBadge(equipment: category)
                            }
                            if let stepTitle {
                                Text("For step: \(stepTitle)")
                                    .font(ReonicTheme.Typography.caption)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                        }
                    }

                    let facts = CameraReviewFormatter.quickFacts(review.facts)
                    if !facts.isEmpty {
                        VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xxs) {
                            ForEach(facts, id: \.self) { line in
                                Text(line)
                                    .font(ReonicTheme.Typography.bodyStrong)
                                    .foregroundStyle(ReonicTheme.Colors.textBody)
                            }
                        }
                        .accessibilityElement(children: .combine)
                    }
                }
                .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
                .padding(.top, ReonicTheme.Spacing.md)
                .padding(.bottom, ReonicTheme.Spacing.lg)
            }

            actionBar
        }
        .background(ReonicTheme.Colors.canvas.ignoresSafeArea())
    }

    @ViewBuilder
    private var photo: some View {
        if let image = UIImage(data: review.jpegData) {
            Image(uiImage: image)
                .resizable()
                .scaledToFit()
                .frame(maxWidth: .infinity, maxHeight: 380)
                .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                        .stroke(ReonicTheme.Colors.border, lineWidth: ReonicTheme.Metrics.borderWidth)
                )
                .accessibilityLabel("Photo you just took")
        } else {
            ReonicEmptyState(systemImage: "photo", title: "Photo could not be shown")
        }
    }

    private var qualityRow: some View {
        let passed = review.passedQuality
        return HStack(alignment: .firstTextBaseline, spacing: ReonicTheme.Spacing.xs) {
            Image(systemName: passed ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                .font(.body.weight(.semibold))
                .foregroundStyle(passed ? ReonicTheme.Colors.success : ReonicTheme.Colors.warning)
                .accessibilityHidden(true)
            Text(CameraReviewFormatter.qualityText(for: review.decision))
                .font(ReonicTheme.Typography.bodyStrong)
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .accessibilityElement(children: .combine)
    }

    private var actionBar: some View {
        ReonicBottomBar {
            VStack(spacing: ReonicTheme.Spacing.xs) {
                if review.passedQuality {
                    ReonicPrimaryButton(
                        title: "Use photo",
                        systemImage: "checkmark.circle.fill",
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                        isLoading: isSaving,
                        action: onUse
                    )
                    ReonicSecondaryButton(
                        title: "Retake photo",
                        systemImage: "arrow.clockwise",
                        isDisabled: isSaving,
                        action: onRetake
                    )
                } else {
                    ReonicPrimaryButton(
                        title: "Retake photo",
                        systemImage: "arrow.clockwise",
                        minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                        action: onRetake
                    )
                    if review.canKeepAnyway {
                        ReonicTertiaryButton(title: "Keep this photo", action: onKeepAnyway)
                    }
                }
            }
        }
    }
}
