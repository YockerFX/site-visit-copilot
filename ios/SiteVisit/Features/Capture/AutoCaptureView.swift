import SwiftUI

/// Clean, full-bleed Walkthrough capture view:
/// - Continuously records client conversation while taking photos (chunked safely < 10 MiB)
/// - Zero debug telemetry bars, zero stacked clutter pills
/// - Backend Gemini Vision is primary; on-device local framing assist is strictly optional (OFF by default)
struct AutoCaptureView: View {
    @Bindable var viewModel: AuditSessionViewModel
    let onSaveAndExit: () -> Void
    let onOpenChecklist: () -> Void
    let onOpenQuickNote: () -> Void
    let onSubmitAudit: () -> Void

    private var elapsedTotalAudio: TimeInterval {
        viewModel.totalWalkthroughAudioSeconds + viewModel.audioDurationSeconds
    }

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            cameraSurface
                .shutterFlashOverlay(photoCount: viewModel.capturedPhotos.count, ignoresSafeArea: true)

            // Subtle top & bottom gradient scrims so controls stay legible over bright/dark walls.
            VStack(spacing: 0) {
                LinearGradient(
                    colors: [.black.opacity(0.65), .clear],
                    startPoint: .top,
                    endPoint: .bottom
                )
                .frame(height: 130)

                Spacer()

                LinearGradient(
                    colors: [.clear, .black.opacity(0.82)],
                    startPoint: .top,
                    endPoint: .bottom
                )
                .frame(height: 240)
            }
            .ignoresSafeArea()
            .allowsHitTesting(false)

            VStack(spacing: 0) {
                topBar

                if let error = viewModel.activeErrorMessage {
                    errorToast(error)
                        .padding(.horizontal, 16)
                        .padding(.top, 10)
                } else if viewModel.isLocalVisionActive {
                    localAssistHint
                        .padding(.horizontal, 16)
                        .padding(.top, 10)
                }

                Spacer()

                if !viewModel.capturedPhotos.isEmpty || !viewModel.audioNotes.isEmpty {
                    capturedFilmstrip
                        .padding(.bottom, 14)
                }

                bottomCaptureControls
                    .padding(.horizontal, 20)
                    .padding(.bottom, 20)
            }
        }
    }

    // MARK: - Camera Surface

    @ViewBuilder
    private var cameraSurface: some View {
        if viewModel.cameraAuthorizationDenied {
            VStack(spacing: 12) {
                Image(systemName: "camera.fill")
                    .font(.system(size: 40))
                    .foregroundStyle(.white.opacity(0.7))
                Text("Camera Access Required")
                    .font(.headline)
                    .foregroundStyle(.white)
                Text("Enable camera permission in iOS Settings to capture site photos.")
                    .font(.subheadline)
                    .foregroundStyle(.white.opacity(0.75))
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 36)
            }
        } else if let session = viewModel.cameraService.previewSession {
            CameraPreviewLayerView(session: session)
                .ignoresSafeArea()
        } else {
            // Clean simulator viewfinder so Walkthrough mode is immediately testable & inspectable.
            ZStack {
                LinearGradient(
                    colors: [Color(hex: 0x161B26), Color(hex: 0x0F131C)],
                    startPoint: .top,
                    endPoint: .bottom
                )
                .ignoresSafeArea()

                VStack(spacing: 14) {
                    Image(systemName: "camera.viewfinder")
                        .font(.system(size: 56, weight: .ultraLight))
                        .foregroundStyle(.white.opacity(0.55))

                    VStack(spacing: 4) {
                        Text("Walkthrough Camera")
                            .font(.headline)
                            .foregroundStyle(.white)
                        Text("Talk with the homeowner and snap photos.\nBackend Gemini Vision fills the checklist on submit.")
                            .font(.subheadline)
                            .foregroundStyle(.white.opacity(0.7))
                            .multilineTextAlignment(.center)
                    }
                    .padding(.horizontal, 32)
                }
            }
        }
    }

    // MARK: - Minimal Top Bar

    private var topBar: some View {
        HStack(spacing: 10) {
            Button(action: onSaveAndExit) {
                Image(systemName: "xmark")
                    .font(.body.weight(.semibold))
                    .foregroundStyle(.white)
                    .frame(width: 40, height: 40)
                    .background(.ultraThinMaterial, in: Circle())
            }
            .accessibilityLabel("Close walkthrough")
            .accessibilityIdentifier("walk.close")

            Spacer()

            // Continuous Walkthrough Audio Recording Control
            Button {
                Task { await viewModel.toggleAudioRecording(zoneId: nil, slotId: nil) }
            } label: {
                HStack(spacing: 8) {
                    Circle()
                        .fill(viewModel.isRecordingAudio ? Color.red : Color.white.opacity(0.5))
                        .frame(width: 9, height: 9)

                    Text(
                        viewModel.isRecordingAudio
                            ? "REC \(TimeDisplay.formatDuration(elapsedTotalAudio))"
                            : (elapsedTotalAudio > 0 ? "Paused \(TimeDisplay.formatDuration(elapsedTotalAudio))" : "Start Audio")
                    )
                    .font(.subheadline.weight(.semibold).monospacedDigit())
                    .foregroundStyle(.white)

                    Image(systemName: viewModel.isRecordingAudio ? "pause.fill" : "mic.fill")
                        .font(.caption.weight(.bold))
                        .foregroundStyle(.white.opacity(0.9))
                }
                .padding(.horizontal, 14)
                .frame(height: 40)
                .background(
                    Capsule()
                        .fill(viewModel.isRecordingAudio ? Color.red.opacity(0.28) : Color.black.opacity(0.45))
                )
                .overlay(
                    Capsule()
                        .strokeBorder(viewModel.isRecordingAudio ? Color.red.opacity(0.8) : Color.white.opacity(0.25), lineWidth: 1)
                )
            }
            .buttonStyle(ReonicTactileButtonStyle())
            .accessibilityLabel(viewModel.isRecordingAudio ? "Pause walkthrough audio" : "Resume walkthrough audio")
            .accessibilityIdentifier("walk.audio")

            Spacer()

            HStack(spacing: 8) {
                Button {
                    viewModel.toggleTorch()
                } label: {
                    Image(systemName: viewModel.isTorchEnabled ? "bolt.fill" : "bolt.slash")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(viewModel.isTorchEnabled ? .yellow : .white)
                        .frame(width: 40, height: 40)
                        .background(.ultraThinMaterial, in: Circle())
                }
                .accessibilityLabel("Toggle flash")
                .accessibilityIdentifier("walk.flash")

                Button(action: onOpenChecklist) {
                    Image(systemName: "checklist")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(.white)
                        .frame(width: 40, height: 40)
                        .background(.ultraThinMaterial, in: Circle())
                }
                .accessibilityLabel("Switch to checklist")
                .accessibilityIdentifier("walk.checklist")
            }
        }
        .padding(.horizontal, 16)
        .padding(.top, 10)
    }

    private var localAssistHint: some View {
        HStack(spacing: 8) {
            Image(systemName: "sparkles")
                .font(.caption.weight(.semibold))
                .foregroundStyle(.white)
            Text(viewModel.aiBannerText)
                .font(.footnote.weight(.medium))
                .foregroundStyle(.white)
                .lineLimit(1)
            Spacer()
            Button(viewModel.autoSnapEnabled ? "Auto" : "Manual") {
                viewModel.toggleAutoSnap()
            }
            .accessibilityIdentifier("walk.autoSnap")
            .font(.caption.weight(.semibold))
            .foregroundStyle(.white)
            .padding(.horizontal, 10)
            .padding(.vertical, 4)
            .background(Color.white.opacity(0.2), in: Capsule())
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
    }

    private func errorToast(_ message: String) -> some View {
        HStack(spacing: 8) {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundStyle(.yellow)
            Text(message)
                .font(.footnote)
                .foregroundStyle(.white)
                .lineLimit(2)
            Spacer()
            Button {
                viewModel.clearError()
            } label: {
                Image(systemName: "xmark")
                    .font(.caption.weight(.bold))
                    .foregroundStyle(.white.opacity(0.8))
            }
        }
        .padding(12)
        .background(Color.black.opacity(0.75), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
    }

    // MARK: - Compact Photo Filmstrip

    private var capturedFilmstrip: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(viewModel.audioNotes.reversed()) { note in
                    Button {
                        viewModel.inspectingAudioNote = note
                    } label: {
                        VStack(spacing: 4) {
                            Image(systemName: "waveform")
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(.white)
                            Text(TimeDisplay.formatDuration(note.durationSeconds))
                                .font(.caption2.weight(.semibold).monospacedDigit())
                                .foregroundStyle(.white.opacity(0.9))
                        }
                        .frame(width: 58, height: 58)
                        .background(Color.black.opacity(0.55), in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                        .overlay(
                            RoundedRectangle(cornerRadius: 8, style: .continuous)
                                .strokeBorder(
                                    note.syncState == .synced ? Color.green.opacity(0.8) : Color.white.opacity(0.7),
                                    lineWidth: 1.5
                                )
                        )
                    }
                    .buttonStyle(ReonicTactileButtonStyle())
                }

                ForEach(viewModel.capturedPhotos.reversed()) { photo in
                    Button {
                        viewModel.inspectingPhoto = photo
                    } label: {
                        LocalPhotoImage(url: photo.resolvedFileURL)
                            .frame(width: 58, height: 58)
                            .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
                            .overlay(
                                RoundedRectangle(cornerRadius: 8, style: .continuous)
                                    .strokeBorder(.white.opacity(0.7), lineWidth: 1.5)
                            )
                    }
                    .buttonStyle(ReonicTactileButtonStyle())
                }
            }
            .padding(.horizontal, 16)
        }
    }

    // MARK: - Clean Bottom Controls (Note · Shutter · Finish & Analyze)

    private var bottomCaptureControls: some View {
        VStack(spacing: 14) {
            HStack(spacing: 0) {
                // Left: Quick Note & photo count
                Button(action: onOpenQuickNote) {
                    VStack(spacing: 4) {
                        Image(systemName: "square.and.pencil")
                            .font(.title3)
                            .foregroundStyle(.white)
                        Text(viewModel.capturedPhotos.isEmpty ? "Note" : "\(viewModel.capturedPhotos.count) photos")
                            .font(.caption2.weight(.medium))
                            .foregroundStyle(.white.opacity(0.85))
                    }
                    .frame(width: 76, height: 54)
                }
                .buttonStyle(ReonicTactileButtonStyle())
                .accessibilityIdentifier("walk.note")

                Spacer()

                // Center: Tactile iOS Shutter
                Button {
                    Task { await viewModel.triggerManualShutter() }
                } label: {
                    ZStack {
                        Circle()
                            .strokeBorder(.white, lineWidth: 4)
                            .frame(width: 76, height: 76)
                        Circle()
                            .fill(.white)
                            .frame(width: 62, height: 62)
                    }
                }
                .buttonStyle(ReonicTactileButtonStyle())
                .accessibilityLabel("Take photo")
                .accessibilityIdentifier("walk.shutter")

                Spacer()

                // Right: Finish & Analyze -> stops audio, uploads photos+audio, runs Gemini Vision
                Button(action: onSubmitAudit) {
                    VStack(spacing: 3) {
                        Image(systemName: "checkmark.circle.fill")
                            .font(.title3)
                        Text("Finish")
                            .font(.caption.weight(.semibold))
                    }
                    .foregroundStyle(.white)
                    .frame(width: 76, height: 54)
                    .background(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .fill(viewModel.canSubmit ? ReonicTheme.Colors.primaryBlue : Color.white.opacity(0.2))
                    )
                }
                .buttonStyle(ReonicTactileButtonStyle())
                .disabled(!viewModel.canSubmit)
                .accessibilityIdentifier("walk.finish")
            }
        }
    }
}

private struct ShutterFlashModifier: ViewModifier {
    let photoCount: Int
    let ignoresSafeArea: Bool
    @State private var opacity: Double = 0

    func body(content: Content) -> some View {
        content
            .overlay {
                if ignoresSafeArea {
                    Color.white
                        .opacity(opacity)
                        .ignoresSafeArea()
                        .allowsHitTesting(false)
                } else {
                    Color.white
                        .opacity(opacity)
                        .allowsHitTesting(false)
                }
            }
            .onChange(of: photoCount) { oldValue, newValue in
                guard newValue > oldValue else { return }
                opacity = 0.65
                DispatchQueue.main.async {
                    withAnimation(.easeOut(duration: 0.22)) {
                        opacity = 0
                    }
                }
            }
    }
}

extension View {
    func shutterFlashOverlay(photoCount: Int, ignoresSafeArea: Bool = false) -> some View {
        modifier(ShutterFlashModifier(photoCount: photoCount, ignoresSafeArea: ignoresSafeArea))
    }
}
