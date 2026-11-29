import Foundation
import AVFoundation
import CoreImage
import SwiftUI
import UIKit

enum CameraServiceError: Error, LocalizedError {
    case cameraUnavailable
    case captureFailed

    var errorDescription: String? {
        switch self {
        case .cameraUnavailable: return "Camera is not available on this device."
        case .captureFailed: return "Could not capture photo."
        }
    }
}

@MainActor
final class LiveCameraService: NSObject, CameraService {
    private(set) var isRunning = false
    private(set) var isTorchEnabled = false
    private(set) var isInterrupted = false
    private(set) var authorizationDenied = false

    var onFrameArrived: (@Sendable (TimeInterval) -> Void)?
    var onEvaluatedFrame: (@Sendable (CameraFramePacket) -> Void)?
    var onInterruptionChanged: (@MainActor (Bool) -> Void)?

    private nonisolated let session = AVCaptureSession()
    private nonisolated let videoQueue = DispatchQueue(label: "com.reonic.sitevisit.camera")
    private nonisolated let videoOutput = AVCaptureVideoDataOutput()
    private nonisolated let photoOutput = AVCapturePhotoOutput()
    private nonisolated let ciContext = CIContext(options: [.useSoftwareRenderer: false])
    private nonisolated let frameGate = FrameGate()

    // Accessed strictly on `videoQueue`
    private nonisolated(unsafe) var isConfigured = false
    private nonisolated(unsafe) var frameAnalysisActive = false
    private nonisolated(unsafe) var videoDevice: AVCaptureDevice?
    private nonisolated(unsafe) var photoContinuation: CheckedContinuation<Data, Error>?
    private var notificationObservers: [NSObjectProtocol] = []

    var previewSession: AVCaptureSession? { session }

    func setFrameAnalysisEnabled(_ enabled: Bool) {
        videoQueue.async { [weak self] in
            self?.frameAnalysisActive = enabled
            if !enabled {
                self?.frameGate.reset()
            }
        }
    }

    override init() {
        super.init()
        observeSessionNotifications()
    }

    deinit {
        for observer in notificationObservers {
            NotificationCenter.default.removeObserver(observer)
        }
    }

    func start() async {
        let status = AVCaptureDevice.authorizationStatus(for: .video)
        switch status {
        case .authorized:
            authorizationDenied = false
        case .notDetermined:
            let granted = await AVCaptureDevice.requestAccess(for: .video)
            authorizationDenied = !granted
            if !granted { return }
        default:
            authorizationDenied = true
            return
        }

        let arrivedCallback = onFrameArrived
        let evaluatedCallback = onEvaluatedFrame

        await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
            videoQueue.async { [weak self] in
                guard let self else {
                    continuation.resume()
                    return
                }
                self.frameArrivedSink = arrivedCallback
                self.evaluatedFrameSink = evaluatedCallback
                if !self.isConfigured {
                    self.configureSessionOnVideoQueue()
                }
                if !self.session.isRunning {
                    self.session.startRunning()
                }
                continuation.resume()
            }
        }
        isRunning = true
    }

    func stop() {
        setTorch(enabled: false)
        videoQueue.async { [weak self] in
            guard let self else { return }
            if self.session.isRunning {
                self.session.stopRunning()
            }
            self.frameGate.reset()
        }
        isRunning = false
    }

    func setTorch(enabled: Bool) {
        videoQueue.async { [weak self] in
            guard let self, let device = self.videoDevice, device.hasTorch else { return }
            do {
                try device.lockForConfiguration()
                device.torchMode = enabled ? .on : .off
                device.unlockForConfiguration()
                Task { @MainActor [weak self] in
                    self?.isTorchEnabled = enabled
                }
            } catch {
                // Keep previous torch state on hardware lock failure.
            }
        }
    }

    func notifySpeechStarted(at timestamp: TimeInterval) {
        videoQueue.async { [weak self] in
            self?.frameGate.speechStarted(at: timestamp)
        }
    }

    func captureStillPhoto() async throws -> Data {
        try await withCheckedThrowingContinuation { continuation in
            videoQueue.async { [weak self] in
                guard let self, self.isConfigured else {
                    continuation.resume(throwing: CameraServiceError.cameraUnavailable)
                    return
                }
                if self.photoContinuation != nil {
                    // Reject overlapping shutter taps cleanly instead of leaking the prior continuation.
                    continuation.resume(throwing: CameraServiceError.captureFailed)
                    return
                }
                self.photoContinuation = continuation
                let settings = AVCapturePhotoSettings(format: [AVVideoCodecKey: AVVideoCodecType.jpeg])
                self.photoOutput.capturePhoto(with: settings, delegate: self)
            }
        }
    }

    // Accessed strictly on `videoQueue`
    private nonisolated(unsafe) var frameArrivedSink: (@Sendable (TimeInterval) -> Void)?
    private nonisolated(unsafe) var evaluatedFrameSink: (@Sendable (CameraFramePacket) -> Void)?

    private nonisolated func configureSessionOnVideoQueue() {
        session.beginConfiguration()
        defer { session.commitConfiguration() }

        // Keep continuous AVAudioSession walkthrough recording uninterrupted while snapping photos.
        session.automaticallyConfiguresApplicationAudioSession = false
        session.sessionPreset = .photo

        guard let device = AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: .back),
              let input = try? AVCaptureDeviceInput(device: device),
              session.canAddInput(input) else {
            return
        }
        session.addInput(input)
        videoDevice = device

        videoOutput.alwaysDiscardsLateVideoFrames = true
        videoOutput.videoSettings = [
            kCVPixelBufferPixelFormatTypeKey as String: Int(kCVPixelFormatType_420YpCbCr8BiPlanarFullRange)
        ]
        videoOutput.setSampleBufferDelegate(self, queue: videoQueue)
        if session.canAddOutput(videoOutput) {
            session.addOutput(videoOutput)
            if let connection = videoOutput.connection(with: .video),
               connection.isVideoRotationAngleSupported(90) {
                connection.videoRotationAngle = 90
            }
        }

        if session.canAddOutput(photoOutput) {
            session.addOutput(photoOutput)
        }

        isConfigured = true
        DebugLog.log("Camera", "AVCaptureSession configured (420f, portrait rotation applied)")
    }

    private func observeSessionNotifications() {
        let interrupted = NotificationCenter.default.addObserver(
            forName: AVCaptureSession.wasInterruptedNotification,
            object: session,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor [weak self] in
                self?.isInterrupted = true
                self?.onInterruptionChanged?(true)
            }
        }
        let resumed = NotificationCenter.default.addObserver(
            forName: AVCaptureSession.interruptionEndedNotification,
            object: session,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor [weak self] in
                self?.isInterrupted = false
                self?.onInterruptionChanged?(false)
            }
        }
        notificationObservers = [interrupted, resumed]
    }

    private nonisolated func encodeJPEG(from pixelBuffer: CVPixelBuffer) -> Data? {
        let ciImage = CIImage(cvPixelBuffer: pixelBuffer)
        let colorSpace = CGColorSpaceCreateDeviceRGB()
        return ciContext.jpegRepresentation(
            of: ciImage,
            colorSpace: colorSpace,
            options: [kCGImageDestinationLossyCompressionQuality as CIImageRepresentationOption: 0.85]
        )
    }
}

extension LiveCameraService: AVCaptureVideoDataOutputSampleBufferDelegate {
    nonisolated func captureOutput(
        _ output: AVCaptureOutput,
        didOutput sampleBuffer: CMSampleBuffer,
        from connection: AVCaptureConnection
    ) {
        // When on-device local vision assist is OFF (default), skip all frame CPU/GPU work.
        guard frameAnalysisActive else { return }

        let now = ProcessInfo.processInfo.systemUptime
        frameArrivedSink?(now)

        guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
        let sample = LumaSample.from(pixelBuffer: pixelBuffer)
        let decision = frameGate.decide(sample: sample, at: now)
        guard decision.evaluate else { return }

        let sharpness = Sharpness.varianceOfLaplacian(pixelBuffer: pixelBuffer) ?? 0
        guard let jpegData = encodeJPEG(from: pixelBuffer) else {
            DebugLog.log("Camera", "encodeJPEG returned nil")
            return
        }

        let w = CVPixelBufferGetWidth(pixelBuffer)
        let h = CVPixelBufferGetHeight(pixelBuffer)
        let motStr = decision.motion.map { String(format: "%.1f", $0) } ?? "nil"
        DebugLog.log("Camera", "Eval frame \(w)x\(h) sharp=\(String(format: "%.1f", sharpness)) mot=\(motStr) jpeg=\(jpegData.count / 1024)KB")

        let packet = CameraFramePacket(
            timestamp: now,
            sharpness: sharpness,
            motion: decision.motion,
            jpegData: jpegData
        )
        evaluatedFrameSink?(packet)
    }
}

extension LiveCameraService: AVCapturePhotoCaptureDelegate {
    nonisolated func photoOutput(
        _ output: AVCapturePhotoOutput,
        didFinishProcessingPhoto photo: AVCapturePhoto,
        error: Error?
    ) {
        let continuation = photoContinuation
        photoContinuation = nil

        if let error {
            continuation?.resume(throwing: error)
            return
        }
        guard let data = photo.fileDataRepresentation() else {
            continuation?.resume(throwing: CameraServiceError.captureFailed)
            return
        }
        continuation?.resume(returning: data)
    }
}

struct CameraPreviewLayerView: UIViewRepresentable {
    let session: AVCaptureSession

    func makeUIView(context: Context) -> PreviewHostView {
        let view = PreviewHostView()
        view.videoPreviewLayer.session = session
        view.videoPreviewLayer.videoGravity = .resizeAspectFill
        return view
    }

    func updateUIView(_ uiView: PreviewHostView, context: Context) {
        if uiView.videoPreviewLayer.session !== session {
            uiView.videoPreviewLayer.session = session
        }
    }

    final class PreviewHostView: UIView {
        override class var layerClass: AnyClass { AVCaptureVideoPreviewLayer.self }

        var videoPreviewLayer: AVCaptureVideoPreviewLayer {
            layer as! AVCaptureVideoPreviewLayer
        }
    }
}

/// Minimal stub for Simulator builds and unit tests.
@MainActor
final class MockCameraService: CameraService {
    private(set) var isRunning = false
    private(set) var isTorchEnabled = false
    private(set) var isInterrupted = false
    private(set) var authorizationDenied = false
    var previewSession: AVCaptureSession? { nil }

    var onFrameArrived: (@Sendable (TimeInterval) -> Void)?
    var onEvaluatedFrame: (@Sendable (CameraFramePacket) -> Void)?
    var onInterruptionChanged: (@MainActor (Bool) -> Void)?

    func start() async {
        isRunning = true
    }

    func stop() {
        isRunning = false
    }

    func setTorch(enabled: Bool) {
        isTorchEnabled = enabled
    }

    func notifySpeechStarted(at timestamp: TimeInterval) {}

    func captureStillPhoto() async throws -> Data {
        Self.makeStubJPEG()
    }

    static func makeStubJPEG(label: String = "SITE VISIT") -> Data {
        let size = CGSize(width: 640, height: 480)
        let renderer = UIGraphicsImageRenderer(size: size)
        let image = renderer.image { context in
            UIColor(red: 0.12, green: 0.16, blue: 0.24, alpha: 1).setFill()
            context.fill(CGRect(origin: .zero, size: size))

            UIColor(red: 0.25, green: 0.45, blue: 0.85, alpha: 1).setStroke()
            let insetRect = CGRect(x: 32, y: 32, width: size.width - 64, height: size.height - 64)
            context.stroke(insetRect)

            let attributes: [NSAttributedString.Key: Any] = [
                .font: UIFont.boldSystemFont(ofSize: 32),
                .foregroundColor: UIColor.white
            ]
            let text = NSAttributedString(string: label, attributes: attributes)
            text.draw(at: CGPoint(x: 64, y: 210))
        }
        return image.jpegData(compressionQuality: 0.85) ?? Data()
    }
}
