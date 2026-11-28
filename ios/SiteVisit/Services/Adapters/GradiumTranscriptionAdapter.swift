import Foundation

enum GradiumVoiceEndpoints {
    static let health = "/health"
    static let transcribe = "/api/voice/transcribe"
}

enum GradiumTranscriptionAdapter {
    static func normalizedBaseURL(_ raw: String) throws -> URL {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        guard
            !trimmed.isEmpty,
            let components = URLComponents(string: trimmed),
            let scheme = components.scheme?.lowercased(),
            scheme == "http" || scheme == "https",
            let host = components.host,
            !host.isEmpty,
            let url = components.url
        else {
            throw VoiceServiceError.invalidBaseURL(raw)
        }
        return url
    }

    static func endpointURL(baseURL rawBase: String, path: String) throws -> URL {
        let base = try normalizedBaseURL(rawBase)
        guard var components = URLComponents(url: base, resolvingAgainstBaseURL: false) else {
            throw VoiceServiceError.invalidBaseURL(rawBase)
        }
        let cleanPath = path.hasPrefix("/") ? path : "/\(path)"
        let existingPath = components.path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        components.path = existingPath.isEmpty ? cleanPath : "/\(existingPath)\(cleanPath)"
        guard let url = components.url else {
            throw VoiceServiceError.invalidBaseURL(rawBase)
        }
        return url
    }

    static func mapHealth(_ dto: VoiceHealthDTO) -> VoiceHealthStatus {
        VoiceHealthStatus(isHealthy: dto.ok, engine: dto.voiceEngine)
    }

    static func mapSegment(_ dto: TranscriptSegmentDTO) -> VoiceTranscriptSegment {
        VoiceTranscriptSegment(
            segment: dto.segment,
            speaker: dto.speaker,
            startSeconds: dto.startS,
            stopSeconds: dto.stopS,
            text: dto.text
        )
    }

    static func mapTranscribe(_ dto: TranscribeResponseDTO) -> VoiceTranscriptResult {
        VoiceTranscriptResult(
            text: dto.text,
            segments: dto.segments.map(mapSegment),
            language: dto.language,
            durationMs: dto.durationMs,
            processMs: dto.processMs,
            frameCount: dto.frameCount,
            trimmedFrames: dto.trimmedFrames,
            residency: dto.residency,
            engine: dto.engine
        )
    }

    static func mapHTTPStatus(_ statusCode: Int, body: Data) -> VoiceServiceError? {
        guard !(200...299).contains(statusCode) else { return nil }
        let detail = (try? JSONDecoder().decode(FastAPIErrorDTO.self, from: body).detail)
            ?? String(data: body, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines)
            ?? "HTTP \(statusCode)"
        switch statusCode {
        case 400:
            return .badRequest(detail)
        case 401:
            return .unauthorized
        case 413:
            return .payloadTooLarge
        case 502:
            return .upstreamFailure(detail)
        case 503:
            return .serverNotConfigured(detail)
        default:
            return .transportFailure("HTTP \(statusCode): \(detail)")
        }
    }

    static func buildMultipartTranscribeBody(
        wavData: Data,
        filename: String,
        language: String,
        speaker: String,
        sampleRate: Int = PCM16WavEncoder.gradiumSampleRate,
        channels: Int = 1,
        trimSilence: Bool = true,
        boundary: String
    ) -> Data {
        var data = Data()
        let lineBreak = "\r\n"

        func appendField(name: String, value: String) {
            data.append(Data("--\(boundary)\(lineBreak)".utf8))
            data.append(Data("Content-Disposition: form-data; name=\"\(name)\"\(lineBreak)\(lineBreak)".utf8))
            data.append(Data("\(value)\(lineBreak)".utf8))
        }

        let safeFilename = filename.lowercased().hasSuffix(".wav") || filename.lowercased().hasSuffix(".pcm")
            ? filename
            : "\(filename).wav"
        let contentType = safeFilename.lowercased().hasSuffix(".pcm") ? "application/octet-stream" : "audio/wav"

        data.append(Data("--\(boundary)\(lineBreak)".utf8))
        data.append(
            Data(
                "Content-Disposition: form-data; name=\"audio\"; filename=\"\(safeFilename)\"\(lineBreak)"
                    .utf8
            )
        )
        data.append(Data("Content-Type: \(contentType)\(lineBreak)\(lineBreak)".utf8))
        data.append(wavData)
        data.append(Data(lineBreak.utf8))

        appendField(name: "language", value: language)
        appendField(name: "speaker", value: speaker)
        appendField(name: "sample_rate", value: String(sampleRate))
        appendField(name: "channels", value: String(channels))
        appendField(name: "trim_silence", value: trimSilence ? "true" : "false")

        data.append(Data("--\(boundary)--\(lineBreak)".utf8))
        return data
    }
}
