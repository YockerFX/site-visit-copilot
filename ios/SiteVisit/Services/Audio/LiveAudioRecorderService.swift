import Foundation
import AVFoundation

enum AudioRecorderError: Error, LocalizedError {
    case microphoneDenied
    case notRecording
    case recorderInitFailed

    var errorDescription: String? {
        switch self {
        case .microphoneDenied: return "Voice note not recorded. Microphone access is off. Turn it on in iPhone Settings."
        case .notRecording: return "Nothing is recording. Tap Talk to start a voice note."
        case .recorderInitFailed: return "Recording did not start. The microphone may be busy. Try again."
        }
    }
}

@MainActor
final class LiveAudioRecorderService: AudioRecorderService {
    private(set) var isRecording = false
    private(set) var elapsedSeconds: TimeInterval = 0
    private(set) var meterLevel: Float = 0
    var onSpeechStarted: ((TimeInterval) -> Void)?

    private var recorder: AVAudioRecorder?
    private var currentFileURL: URL?
    private var meterTask: Task<Void, Never>?
    private var startedAt: Date?

    func startRecording(visitId: String) async throws -> URL {
        let granted = await requestMicrophonePermission()
        guard granted else {
            throw AudioRecorderError.microphoneDenied
        }

        let audioSession = AVAudioSession.sharedInstance()
        try audioSession.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker, .allowBluetooth])
        try audioSession.setActive(true)

        let fileURL = FileManager.default.temporaryDirectory
            .appendingPathComponent("note-\(UUID().uuidString).wav")

        // Record 24 kHz mono signed 16-bit little-endian PCM WAV for Gradium STT (/api/voice/transcribe).
        let settings: [String: Any] = [
            AVFormatIDKey: Int(kAudioFormatLinearPCM),
            AVSampleRateKey: PCM16WavEncoder.gradiumSampleRate,
            AVNumberOfChannelsKey: 1,
            AVLinearPCMBitDepthKey: 16,
            AVLinearPCMIsFloatKey: false,
            AVLinearPCMIsBigEndianKey: false,
        ]

        let audioRecorder = try AVAudioRecorder(url: fileURL, settings: settings)
        audioRecorder.isMeteringEnabled = true
        guard audioRecorder.record() else {
            throw AudioRecorderError.recorderInitFailed
        }

        recorder = audioRecorder
        currentFileURL = fileURL
        startedAt = Date()
        elapsedSeconds = 0
        meterLevel = 0.2
        isRecording = true

        onSpeechStarted?(ProcessInfo.processInfo.systemUptime)
        startMeteringLoop()

        return fileURL
    }

    func stopRecording(visitId: String, zoneId: String?, slotId: String?) async throws -> AudioNote {
        guard isRecording, let recorder, let fileURL = currentFileURL else {
            throw AudioRecorderError.notRecording
        }

        meterTask?.cancel()
        meterTask = nil

        let duration = max(1.0, recorder.currentTime > 0 ? recorder.currentTime : Date().timeIntervalSince(startedAt ?? Date()))
        recorder.stop()
        self.recorder = nil
        self.currentFileURL = nil
        self.isRecording = false
        self.elapsedSeconds = 0
        self.meterLevel = 0

        return AudioNote(
            id: UUID().uuidString,
            visitId: visitId,
            zoneId: zoneId,
            slotId: slotId,
            localFilePath: fileURL.path,
            durationSeconds: duration,
            capturedAt: Date(),
            transcriptPreview: nil,
            syncState: .capturedOffline
        )
    }

    private func startMeteringLoop() {
        meterTask?.cancel()
        meterTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(100))
                guard let self, let recorder = self.recorder, self.isRecording else { break }
                recorder.updateMeters()
                let power = recorder.averagePower(forChannel: 0) // -160...0 dB
                let normalized = max(0.05, min(1.0, (power + 50.0) / 50.0))
                self.meterLevel = normalized
                self.elapsedSeconds = recorder.currentTime
            }
        }
    }

    private func requestMicrophonePermission() async -> Bool {
        switch AVAudioApplication.shared.recordPermission {
        case .granted:
            return true
        case .denied:
            return false
        case .undetermined:
            return await AVAudioApplication.requestRecordPermission()
        @unknown default:
            return false
        }
    }
}

/// Minimal stub for Simulator builds and unit tests.
@MainActor
final class MockAudioRecorderService: AudioRecorderService {
    private(set) var isRecording = false
    private(set) var elapsedSeconds: TimeInterval = 0
    private(set) var meterLevel: Float = 0
    var onSpeechStarted: ((TimeInterval) -> Void)?

    private var timerTask: Task<Void, Never>?
    private var tempURL: URL?

    func startRecording(visitId: String) async throws -> URL {
        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("sim-note-\(UUID().uuidString).wav")
        let pcm = PCM16WavEncoder.generateDemoTonePCM16(
            sampleRate: PCM16WavEncoder.gradiumSampleRate,
            durationSeconds: 0.48
        )
        let wav = PCM16WavEncoder.encodeWAV(
            pcm16Data: pcm,
            sampleRate: PCM16WavEncoder.gradiumSampleRate,
            channels: 1
        )
        try wav.write(to: url, options: .atomic)
        tempURL = url
        isRecording = true
        elapsedSeconds = 0
        meterLevel = 0.55
        onSpeechStarted?(ProcessInfo.processInfo.systemUptime)

        timerTask?.cancel()
        timerTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(250))
                guard let self, self.isRecording else { break }
                self.elapsedSeconds += 0.25
                self.meterLevel = Float(0.35 + 0.5 * abs(sin(self.elapsedSeconds * 3.0)))
            }
        }
        return url
    }

    func stopRecording(visitId: String, zoneId: String?, slotId: String?) async throws -> AudioNote {
        guard isRecording else {
            throw AudioRecorderError.notRecording
        }
        timerTask?.cancel()
        timerTask = nil
        let duration = max(2.0, elapsedSeconds)
        let path = tempURL?.path ?? FileManager.default.temporaryDirectory.appendingPathComponent("sim.wav").path
        isRecording = false
        elapsedSeconds = 0
        meterLevel = 0

        return AudioNote(
            id: UUID().uuidString,
            visitId: visitId,
            zoneId: zoneId,
            slotId: slotId,
            localFilePath: path,
            durationSeconds: duration,
            capturedAt: Date(),
            transcriptPreview: nil,
            syncState: .capturedOffline
        )
    }
}
