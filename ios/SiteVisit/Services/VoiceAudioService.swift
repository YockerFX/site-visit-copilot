import AVFoundation
import Foundation

enum VoiceAudioError: LocalizedError {
    case microphoneDenied
    case recorderStartFailed
    case emptyRecording
    case audioFormatUnsupported

    var errorDescription: String? {
        switch self {
        case .microphoneDenied:
            return "Microphone access denied. Enable it in iOS Settings."
        case .recorderStartFailed:
            return "Could not start audio recording."
        case .emptyRecording:
            return "Recording was empty. Tap and speak clearly."
        case .audioFormatUnsupported:
            return "Failed to convert microphone audio to 24 kHz PCM16."
        }
    }
}

@MainActor
final class VoiceNoteRecorder {
    private var recorder: AVAudioRecorder?
    private var tempURL: URL?
    private var meterTimer: Timer?
    var onLevelUpdate: ((Float) -> Void)?

    func requestPermission() async -> Bool {
        await withCheckedContinuation { continuation in
            AVAudioApplication.requestRecordPermission { granted in
                continuation.resume(returning: granted)
            }
        }
    }

    func startRecording() async throws {
        let granted = await requestPermission()
        guard granted else { throw VoiceAudioError.microphoneDenied }

        let session = AVAudioSession.sharedInstance()
        try session.setCategory(
            .playAndRecord,
            mode: .spokenAudio,
            options: [.defaultToSpeaker]
        )
        try session.setActive(true)

        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("sitevisit-\(UUID().uuidString).wav")
        let settings: [String: Any] = [
            AVFormatIDKey: Int(kAudioFormatLinearPCM),
            AVSampleRateKey: 24_000.0,
            AVNumberOfChannelsKey: 1,
            AVLinearPCMBitDepthKey: 16,
            AVLinearPCMIsBigEndianKey: false,
            AVLinearPCMIsFloatKey: false,
        ]
        let rec = try AVAudioRecorder(url: url, settings: settings)
        rec.isMeteringEnabled = true
        guard rec.prepareToRecord(), rec.record() else {
            throw VoiceAudioError.recorderStartFailed
        }
        recorder = rec
        tempURL = url

        meterTimer?.invalidate()
        meterTimer = Timer.scheduledTimer(withTimeInterval: 0.08, repeats: true) { [weak self] _ in
            Task { @MainActor [weak self] in
                guard let self, let rec = self.recorder, rec.isRecording else { return }
                rec.updateMeters()
                let power = rec.averagePower(forChannel: 0) // -160..0 dB
                let normalized = max(0, min(1, (power + 50) / 50))
                self.onLevelUpdate?(normalized)
            }
        }
    }

    func stopRecording() throws -> Data {
        meterTimer?.invalidate()
        meterTimer = nil
        onLevelUpdate?(0)

        recorder?.stop()
        recorder = nil
        defer {
            if let url = tempURL {
                try? FileManager.default.removeItem(at: url)
            }
            tempURL = nil
        }

        guard let url = tempURL,
              let data = try? Data(contentsOf: url),
              data.count > 44
        else {
            throw VoiceAudioError.emptyRecording
        }
        return data
    }

    func cancelRecording() {
        meterTimer?.invalidate()
        meterTimer = nil
        onLevelUpdate?(0)
        recorder?.stop()
        recorder = nil
        if let url = tempURL {
            try? FileManager.default.removeItem(at: url)
        }
        tempURL = nil
    }
}

@MainActor
final class CopilotAudioPlayer: NSObject, AVAudioPlayerDelegate {
    private var player: AVAudioPlayer?
    var onPlayingChanged: ((Bool) -> Void)?

    func play(wavData: Data, keepRecordingSession: Bool = false) throws {
        stop()
        let session = AVAudioSession.sharedInstance()
        if keepRecordingSession {
            try session.setCategory(
                .playAndRecord,
                mode: .voiceChat,
                options: [.defaultToSpeaker]
            )
        } else {
            try session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
        }
        try session.setActive(true)

        let audioPlayer = try AVAudioPlayer(data: wavData)
        audioPlayer.delegate = self
        audioPlayer.prepareToPlay()
        player = audioPlayer
        onPlayingChanged?(true)
        audioPlayer.play()
    }

    func stop() {
        player?.stop()
        player = nil
        onPlayingChanged?(false)
    }

    nonisolated func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        Task { @MainActor [weak self] in
            self?.player = nil
            self?.onPlayingChanged?(false)
        }
    }
}

@MainActor
final class LiveVoiceStreamClient {
    private var webSocketTask: URLSessionWebSocketTask?
    private var audioEngine: AVAudioEngine?
    private var receiveTask: Task<Void, Never>?
    private var isStopping = false

    var onEvent: ((LiveVoiceEvent) -> Void)?
    var onLevelUpdate: ((Float) -> Void)?

    func start(
        wsURL: URL,
        apiToken: String,
        visitId: String,
        language: String,
        speakReplies: Bool,
        autoVad: Bool = true
    ) async throws {
        let granted = await withCheckedContinuation { continuation in
            AVAudioApplication.requestRecordPermission { ok in
                continuation.resume(returning: ok)
            }
        }
        guard granted else { throw VoiceAudioError.microphoneDenied }

        isStopping = false

        var req = URLRequest(url: wsURL)
        req.setValue("Bearer \(apiToken)", forHTTPHeaderField: "Authorization")
        let ws = URLSession.shared.webSocketTask(with: req)
        ws.maximumMessageSize = 16 * 1024 * 1024
        webSocketTask = ws
        ws.resume()

        let startPayload: [String: Any] = [
            "type": "start",
            "language": language,
            "sample_rate": 24_000,
            "visit_id": visitId,
            "speaker": "consultant",
            "speak_replies": speakReplies,
            "auto_vad": autoVad,
        ]
        let startData = try JSONSerialization.data(withJSONObject: startPayload)
        if let startText = String(data: startData, encoding: .utf8) {
            try await ws.send(.string(startText))
        }

        receiveTask = Task { [weak self] in
            await self?.receiveLoop(ws: ws)
        }

        try startMicStreaming(ws: ws)
    }

    func commitTurn() {
        guard let ws = webSocketTask else { return }
        ws.send(.string("{\"type\":\"commit\"}")) { _ in }
    }

    func stop() {
        audioEngine?.inputNode.removeTap(onBus: 0)
        audioEngine?.stop()
        audioEngine = nil
        onLevelUpdate?(0)

        guard let ws = webSocketTask else { return }
        ws.send(.string("{\"type\":\"stop\"}")) { _ in }

        // Keep the socket alive briefly so final transcript, checklist_update, and reply_audio arrive.
        Task { @MainActor [weak self] in
            try? await Task.sleep(for: .seconds(10))
            guard let self, self.webSocketTask === ws else { return }
            self.forceClose()
        }
    }

    func forceClose() {
        isStopping = true
        audioEngine?.inputNode.removeTap(onBus: 0)
        audioEngine?.stop()
        audioEngine = nil
        onLevelUpdate?(0)
        webSocketTask?.cancel(with: .normalClosure, reason: nil)
        webSocketTask = nil
        receiveTask?.cancel()
        receiveTask = nil
    }

    private func startMicStreaming(ws: URLSessionWebSocketTask) throws {
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(
            .playAndRecord,
            mode: .voiceChat,
            options: [.defaultToSpeaker]
        )
        try session.setActive(true)

        let engine = AVAudioEngine()
        let inputNode = engine.inputNode
        let inputFormat = inputNode.outputFormat(forBus: 0)
        guard let targetFormat = AVAudioFormat(
            commonFormat: .pcmFormatInt16,
            sampleRate: 24_000,
            channels: 1,
            interleaved: true
        ),
            let converter = AVAudioConverter(from: inputFormat, to: targetFormat)
        else {
            throw VoiceAudioError.audioFormatUnsupported
        }

        let levelCallback = onLevelUpdate
        inputNode.installTap(onBus: 0, bufferSize: 2048, format: inputFormat) { buffer, _ in
            let ratio = targetFormat.sampleRate / max(1, inputFormat.sampleRate)
            let capacity = AVAudioFrameCount(Double(buffer.frameLength) * ratio) + 64
            guard let converted = AVAudioPCMBuffer(pcmFormat: targetFormat, frameCapacity: capacity) else {
                return
            }

            var hasSupplied = false
            var convertErr: NSError?
            let status = converter.convert(to: converted, error: &convertErr) { _, outStatus in
                if hasSupplied {
                    outStatus.pointee = .noDataNow
                    return nil
                }
                hasSupplied = true
                outStatus.pointee = .haveData
                return buffer
            }

            guard status != .error, convertErr == nil, converted.frameLength > 0,
                  let int16Ptr = converted.int16ChannelData?[0]
            else { return }

            let count = Int(converted.frameLength)
            let data = Data(bytes: int16Ptr, count: count * MemoryLayout<Int16>.size)
            ws.send(.data(data)) { _ in }

            var sumSquares: Double = 0
            for i in 0..<count {
                let sample = Double(int16Ptr[i]) / 32768.0
                sumSquares += sample * sample
            }
            let rms = Float(sqrt(sumSquares / Double(max(1, count))))
            let level = min(1, rms * 5.0)
            Task { @MainActor in
                levelCallback?(level)
            }
        }

        engine.prepare()
        try engine.start()
        audioEngine = engine
    }

    private func receiveLoop(ws: URLSessionWebSocketTask) async {
        while !Task.isCancelled {
            do {
                let msg = try await ws.receive()
                guard case .string(let text) = msg,
                      let data = text.data(using: .utf8),
                      let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                      let type = obj["type"] as? String
                else {
                    continue
                }

                switch type {
                case "ready":
                    let engine = obj["engine"] as? String ?? "gradium-sdk"
                    let residency = obj["residency"] as? String ?? "eu"
                    let vid = obj["visit_id"] as? String
                    onEvent?(.ready(engine: engine, residency: residency, visitId: vid))
                case "partial":
                    if let chunk = obj["text"] as? String {
                        onEvent?(.partial(text: chunk))
                    }
                case "transcript":
                    if let full = obj["text"] as? String {
                        onEvent?(.transcript(text: full))
                    }
                case "checklist_update":
                    if let update = try? JSONDecoder().decode(LiveChecklistUpdate.self, from: data) {
                        onEvent?(.checklistUpdate(update))
                    }
                case "reply_text":
                    if let reply = obj["text"] as? String {
                        onEvent?(.replyText(text: reply))
                    }
                case "reply_audio":
                    if let b64 = obj["audio"] as? String,
                       let wav = Data(base64Encoded: b64) {
                        onEvent?(.replyAudio(wavData: wav))
                    }
                case "tts_error":
                    let detail = obj["detail"] as? String ?? "Sprachausgabe vorübergehend nicht verfügbar."
                    onEvent?(.ttsWarning(detail: detail))
                case "error", "checklist_error":
                    let detail = obj["detail"] as? String ?? "Voice-Stream Fehler"
                    onEvent?(.error(detail: detail))
                case "end_of_stream":
                    onEvent?(.endOfStream)
                    forceClose()
                    return
                default:
                    break
                }
            } catch {
                if !isStopping {
                    onEvent?(.error(detail: error.localizedDescription))
                }
                return
            }
        }
    }
}
