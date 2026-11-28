import Foundation

@MainActor
protocol AudioRecorderService: AnyObject {
    var isRecording: Bool { get }
    var elapsedSeconds: TimeInterval { get }
    var meterLevel: Float { get }
    var onSpeechStarted: ((TimeInterval) -> Void)? { get set }

    func startRecording(visitId: String) async throws -> URL
    func stopRecording(visitId: String, zoneId: String?, slotId: String?) async throws -> AudioNote
}
