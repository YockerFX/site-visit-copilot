import Foundation
import AVFoundation

struct CameraFramePacket: Sendable {
    let timestamp: TimeInterval
    let sharpness: Double
    let motion: Double?
    let jpegData: Data
}

@MainActor
protocol CameraService: AnyObject {
    var isRunning: Bool { get }
    var isTorchEnabled: Bool { get }
    var isInterrupted: Bool { get }
    var authorizationDenied: Bool { get }
    var previewSession: AVCaptureSession? { get }

    /// Called on the camera's serial video queue for every arriving frame timestamp.
    var onFrameArrived: (@Sendable (TimeInterval) -> Void)? { get set }
    /// Called on the camera's serial video queue when a gated frame is scored and JPEG-encoded.
    var onEvaluatedFrame: (@Sendable (CameraFramePacket) -> Void)? { get set }
    /// Called when the camera session is interrupted or resumed.
    var onInterruptionChanged: (@MainActor (Bool) -> Void)? { get set }

    func start() async
    func stop()
    func setTorch(enabled: Bool)
    func notifySpeechStarted(at timestamp: TimeInterval)
    func captureStillPhoto() async throws -> Data
}
