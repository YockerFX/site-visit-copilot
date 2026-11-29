import SwiftUI
import UIKit

struct AutoCaptureView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let onOpenQuickNote: () -> Void
    let onSubmitAudit: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            ZStack(alignment: .top) {
                cameraSurface

                VStack(spacing: 10) {
                    solidTopAIBanner
                    utilityControlRow
                    debugTelemetryPill
                    Spacer()
                    if !viewModel.capturedPhotos.isEmpty {
                        capturedFilmstrip
                    }
                }
                .padding(.horizontal, 12)
                .padding(.top, 10)
                .padding(.bottom, 10)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

            bottomControlDeck
        }
    }

    @ViewBuilder
    private var cameraSurface: some View {
        if let session = viewModel.cameraService.previewSession {
            CameraPreviewLayerView(session: session)
                .ignoresSafeArea(edges: .horizontal)
        } else {
            ZStack {
                Color(hex: 0x0F172A)
                VStack(spacing: 14) {
                    Image(systemName: viewModel.cameraAuthorizationDenied ? "camera.fill.badge.ellipsis" : "camera.viewfinder")
                        .font(.system(size: 52))
                        .foregroundStyle(.white.opacity(0.8))

                    Text(viewModel.cameraAuthorizationDenied
                         ? "Camera Permission Denied"
                         : "Simulator Camera Stub")
                        .font(.title3.weight(.bold))
                        .foregroundStyle(.white)

                    Text(viewModel.cameraAuthorizationDenied
                         ? "Enable Camera access in iPhone Settings to use live Auto Capture."
                         : "Real camera + Vision OCR runs on your physical iPhone. Tap shutter below to add a stub photo.")
                        .font(.subheadline)
                        .foregroundStyle(.white.opacity(0.75))
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 28)

                    #if targetEnvironment(simulator)
                    Button {
                        Task {
                            let stubData = MockCameraService.makeStubJPEG(label: "AUTO STUB")
                            let nextCat = viewModel.checklist.allSlots.first {
                                $0.kind == .photo && $0.status == .pending
                            }?.targetCategory ?? .meterCabinet
                            await viewModel.handleAutoCapturedPhoto(
                                jpegData: stubData,
                                category: nextCat,
                                sharpness: 140.0,
                                facts: []
                            )
                        }
                    } label: {
                        Label("Simulate Auto-Snap", systemImage: "sparkles")
                            .font(.headline)
                            .foregroundStyle(.white)
                            .padding(.horizontal, 20)
                            .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
                            .background(Capsule().fill(ReonicTheme.Colors.primaryBlue))
                    }
                    .buttonStyle(.reonicPressable)
                    #endif
                }
            }
        }
    }

    private var solidTopAIBanner: some View {
        let style = bannerStyle(for: viewModel.aiState)
        return HStack(spacing: 10) {
            Image(systemName: style.icon)
                .font(.title3.weight(.bold))
                .foregroundStyle(style.foreground)

            Text(viewModel.aiBannerText)
                .font(.subheadline.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)

            Spacer(minLength: 4)

            if viewModel.aiState == .cameraLost {
                Button("Retry") {
                    Task { await viewModel.startCameraPipeline() }
                }
                .font(.caption.weight(.bold))
                .foregroundStyle(.white)
                .padding(.horizontal, 14)
                .frame(minWidth: ReonicTheme.Metrics.minButtonHeight, minHeight: ReonicTheme.Metrics.minButtonHeight)
                .background(Capsule().fill(ReonicTheme.Colors.danger))
            } else if viewModel.activeAlertMessage != nil {
                Button("OK") {
                    viewModel.dismissAlertBanner()
                }
                .font(.caption.weight(.bold))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .padding(.horizontal, 14)
                .frame(minWidth: ReonicTheme.Metrics.minButtonHeight, minHeight: ReonicTheme.Metrics.minButtonHeight)
                .background(Capsule().fill(ReonicTheme.Colors.card))
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(style.background)
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .stroke(style.border, lineWidth: 1.5)
        )
        .accessibilityElement(children: .contain)
    }

    private var utilityControlRow: some View {
        HStack(spacing: 8) {
            Button {
                onOpenQuickNote()
            } label: {
                Label("Note", systemImage: "square.and.pencil")
                    .font(.caption.weight(.bold))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .padding(.horizontal, 14)
                    .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
                    .background(Capsule().fill(ReonicTheme.Colors.card))
            }
            .buttonStyle(.reonicPressable)
            .accessibilityLabel("Add quick field note")
            .accessibilityHint("Opens text field to save a quick note for this visit")

            Spacer()

            Button {
                viewModel.toggleAutoSnap()
            } label: {
                HStack(spacing: 5) {
                    Image(systemName: viewModel.autoSnapEnabled ? "sparkles" : "pause.circle.fill")
                        .accessibilityHidden(true)
                    Text(viewModel.autoSnapEnabled ? "AI Auto-Snap: ON" : "AI Auto-Snap: OFF")
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .font(.caption.weight(.bold))
                .foregroundStyle(viewModel.autoSnapEnabled ? ReonicTheme.Colors.success : ReonicTheme.Colors.textPrimary)
                .padding(.horizontal, 14)
                .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
                .background(Capsule().fill(ReonicTheme.Colors.card))
            }
            .buttonStyle(.reonicPressable)
            .accessibilityLabel(viewModel.autoSnapEnabled ? "AI Auto-Snap is on" : "AI Auto-Snap is off")
            .accessibilityHint("Toggles automatic photo capture when equipment is detected")

            Button {
                viewModel.toggleTorch()
            } label: {
                Image(systemName: viewModel.isTorchEnabled ? "flashlight.on.fill" : "flashlight.off.fill")
                    .font(.title3.weight(.bold))
                    .foregroundStyle(viewModel.isTorchEnabled ? ReonicTheme.Colors.warning : ReonicTheme.Colors.textPrimary)
                    .frame(width: ReonicTheme.Metrics.minButtonHeight, height: ReonicTheme.Metrics.minButtonHeight)
                    .background(Circle().fill(ReonicTheme.Colors.card))
            }
            .buttonStyle(.reonicPressable)
            .accessibilityLabel(viewModel.isTorchEnabled ? "Turn flashlight off" : "Turn flashlight on")
            .accessibilityHint("Toggles camera flashlight for dark basements")
        }
    }

    private var debugTelemetryPill: some View {
        Text(viewModel.debugStatusLine)
            .font(.system(.caption2, design: .monospaced).weight(.semibold))
            .foregroundStyle(.white)
            .lineLimit(2)
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .fill(Color.black.opacity(0.75))
            )
    }

    private var capturedFilmstrip: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 10) {
                ForEach(viewModel.capturedPhotos.reversed()) { photo in
                    Button {
                        viewModel.inspectingPhoto = photo
                    } label: {
                        VStack(spacing: 3) {
                            photoThumbnail(photo)
                                .frame(width: 60, height: 60)
                                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                                .overlay(
                                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                                        .stroke(Color.white, lineWidth: 2)
                                )
                            Text(photo.dynamicLabel ?? photo.detectedCategory?.shortLabel ?? "Site")
                                .font(.caption2.weight(.bold))
                                .lineLimit(1)
                                .frame(maxWidth: 76)
                                .foregroundStyle(.white)
                                .padding(.horizontal, 6)
                                .padding(.vertical, 2)
                                .background(Capsule().fill(Color.black.opacity(0.75)))
                        }
                    }
                    .buttonStyle(.reonicPressable)
                    .accessibilityLabel("Inspect captured photo: \(photo.dynamicLabel ?? photo.detectedCategory?.displayName ?? "Site photo")")
                    .accessibilityHint("Opens photo details to reassign slot or delete")
                }
            }
            .padding(.horizontal, 4)
        }
    }

    @ViewBuilder
    private func photoThumbnail(_ photo: CapturedPhoto) -> some View {
        if let data = try? Data(contentsOf: photo.resolvedFileURL),
           let uiImage = UIImage(data: data) {
            Image(uiImage: uiImage)
                .resizable()
                .scaledToFill()
        } else {
            ZStack {
                Color.gray.opacity(0.4)
                Image(systemName: "photo")
                    .foregroundStyle(.white)
            }
        }
    }

    private var bottomControlDeck: some View {
        VStack(spacing: 10) {
            if viewModel.isRecordingAudio {
                WaveformCard(
                    isRecording: true,
                    elapsedSeconds: viewModel.audioDurationSeconds,
                    meterLevel: viewModel.audioMeterLevel,
                    title: "Recording — Tap Mic to Stop"
                )
            }

            HStack(spacing: 12) {
                Button {
                    Task { await viewModel.toggleAudioRecording(zoneId: nil, slotId: nil) }
                } label: {
                    VStack(spacing: 4) {
                        Image(systemName: viewModel.isRecordingAudio ? "stop.circle.fill" : "mic.fill")
                            .font(.title2.weight(.bold))
                        Text(viewModel.isRecordingAudio ? "Stop" : "Audio")
                            .font(.caption.weight(.bold))
                    }
                    .foregroundStyle(viewModel.isRecordingAudio ? .white : ReonicTheme.Colors.textPrimary)
                    .frame(minWidth: 74, minHeight: 64)
                    .background(
                        RoundedRectangle(cornerRadius: 14, style: .continuous)
                            .fill(viewModel.isRecordingAudio ? ReonicTheme.Colors.danger : ReonicTheme.Colors.neutralTint)
                    )
                }
                .buttonStyle(.reonicPressable)
                .accessibilityLabel(viewModel.isRecordingAudio ? "Stop audio recording" : "Record audio note")
                .accessibilityHint("Tap to start or stop recording a voice note")

                Spacer(minLength: 4)

                Button {
                    Task { await viewModel.triggerManualShutter(slotId: nil) }
                } label: {
                    ZStack {
                        Circle()
                            .stroke(ReonicTheme.Colors.textPrimary, lineWidth: 4)
                            .frame(width: 72, height: 72)
                        Circle()
                            .fill(ReonicTheme.Colors.primaryBlue)
                            .frame(width: 58, height: 58)
                        Image(systemName: "camera.fill")
                            .font(.title2.weight(.bold))
                            .foregroundStyle(.white)
                    }
                }
                .buttonStyle(.reonicPressable)
                .accessibilityLabel("Take manual photo")
                .accessibilityHint("Captures a photo immediately")

                Spacer(minLength: 4)

                Button {
                    onSubmitAudit()
                } label: {
                    VStack(spacing: 3) {
                        Text("Submit Audit")
                            .font(.subheadline.weight(.bold))
                            .lineLimit(nil)
                            .fixedSize(horizontal: false, vertical: true)
                        Text("\(viewModel.capturedPhotos.count) photos • \(viewModel.audioNotes.count) audio")
                            .font(.caption2.weight(.semibold))
                            .lineLimit(nil)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    .foregroundStyle(.white)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 6)
                    .frame(minWidth: 112, minHeight: 64)
                    .background(
                        RoundedRectangle(cornerRadius: 14, style: .continuous)
                            .fill(viewModel.canSubmit ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.textSecondary.opacity(0.45))
                    )
                }
                .buttonStyle(.reonicPressable)
                .disabled(!viewModel.canSubmit)
                .accessibilityLabel("Submit Audit, \(viewModel.capturedPhotos.count) photos and \(viewModel.audioNotes.count) audio notes")
            }
        }
        .padding(.horizontal, 14)
        .padding(.top, 12)
        .padding(.bottom, 14)
        .background(ReonicTheme.Colors.card)
        .overlay(alignment: .top) {
            Divider()
        }
    }

    private func bannerStyle(for state: CaptureCoachUIState) -> (background: Color, border: Color, foreground: Color, icon: String) {
        switch state {
        case .scanning:
            return (ReonicTheme.Colors.card, ReonicTheme.Colors.border, ReonicTheme.Colors.primaryBlue, "viewfinder")
        case .holdStill:
            return (ReonicTheme.Colors.warningTint, ReonicTheme.Colors.warning, ReonicTheme.Colors.warning, "hand.raised.fill")
        case .sharp:
            return (ReonicTheme.Colors.secondarySurface, ReonicTheme.Colors.primaryBlue, ReonicTheme.Colors.primaryBlue, "scope")
        case .autoCaptured:
            return (ReonicTheme.Colors.successTint, ReonicTheme.Colors.success, ReonicTheme.Colors.success, "checkmark.circle.fill")
        case .triggerAlert:
            return (ReonicTheme.Colors.warningTint, ReonicTheme.Colors.danger, ReonicTheme.Colors.danger, "exclamationmark.triangle.fill")
        case .cameraLost:
            return (ReonicTheme.Colors.dangerTint, ReonicTheme.Colors.danger, ReonicTheme.Colors.danger, "video.slash.fill")
        }
    }
}
