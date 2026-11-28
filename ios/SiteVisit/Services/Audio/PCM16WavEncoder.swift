import Foundation

enum PCM16WavEncoder {
    static let gradiumSampleRate = 24_000
    static let gradiumFrameSamples = 1_920 // 80 ms at 24 kHz
    static let gradiumFrameByteCount = gradiumFrameSamples * MemoryLayout<Int16>.size // 3,840 bytes

    static func encodeWAV(pcm16Data: Data, sampleRate: Int, channels: Int = 1) -> Data {
        let bitsPerSample: UInt16 = 16
        let channelCount = UInt16(max(1, channels))
        let safeRate = UInt32(max(8_000, sampleRate))
        let blockAlign = channelCount * (bitsPerSample / 8)
        let byteRate = safeRate * UInt32(blockAlign)
        let dataSize = UInt32(pcm16Data.count)
        let riffChunkSize = UInt32(36) + dataSize

        var wav = Data(capacity: 44 + pcm16Data.count)
        wav.append(Data("RIFF".utf8))
        wav.appendLittleEndian(riffChunkSize)
        wav.append(Data("WAVE".utf8))

        wav.append(Data("fmt ".utf8))
        wav.appendLittleEndian(UInt32(16)) // PCM fmt chunk size
        wav.appendLittleEndian(UInt16(1)) // PCM format tag
        wav.appendLittleEndian(channelCount)
        wav.appendLittleEndian(safeRate)
        wav.appendLittleEndian(byteRate)
        wav.appendLittleEndian(blockAlign)
        wav.appendLittleEndian(bitsPerSample)

        wav.append(Data("data".utf8))
        wav.appendLittleEndian(dataSize)
        wav.append(pcm16Data)
        return wav
    }

    static func generateDemoTonePCM16(
        sampleRate: Int = gradiumSampleRate,
        durationSeconds: Double = 0.48,
        frequencyHz: Double = 440.0,
        amplitude: Double = 0.25
    ) -> Data {
        let totalSamples = max(gradiumFrameSamples, Int(Double(sampleRate) * durationSeconds))
        var data = Data(capacity: totalSamples * MemoryLayout<Int16>.size)
        let scale = Double(Int16.max) * min(max(amplitude, 0.0), 0.95)
        for index in 0..<totalSamples {
            let phase = 2.0 * Double.pi * frequencyHz * (Double(index) / Double(sampleRate))
            let sample = Int16(sin(phase) * scale)
            data.appendLittleEndian(sample)
        }
        return data
    }

    static func computeNormalizedRMS(pcm16Data: Data) -> Float {
        let sampleCount = pcm16Data.count / MemoryLayout<Int16>.size
        guard sampleCount > 0 else { return 0 }

        var sumSquares: Double = 0
        pcm16Data.withUnsafeBytes { rawBuffer in
            let samples = rawBuffer.bindMemory(to: Int16.self)
            for idx in 0..<sampleCount {
                let normalized = Double(samples[idx]) / Double(Int16.max)
                sumSquares += normalized * normalized
            }
        }
        let rms = sqrt(sumSquares / Double(sampleCount))
        // Boost low mic RMS for readable live waveform bars while capping to 1.0
        return Float(min(1.0, rms * 4.0))
    }
}

private extension Data {
    mutating func appendLittleEndian<T: FixedWidthInteger>(_ value: T) {
        var littleEndianValue = value.littleEndian
        Swift.withUnsafeBytes(of: &littleEndianValue) { bytes in
            append(contentsOf: bytes)
        }
    }
}
