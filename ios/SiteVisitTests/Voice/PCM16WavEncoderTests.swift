import XCTest
@testable import SiteVisit

final class PCM16WavEncoderTests: XCTestCase {
    func testEncodeWAVWritesValidRIFFHeader() {
        let pcm = PCM16WavEncoder.generateDemoTonePCM16(
            sampleRate: 24_000,
            durationSeconds: 0.16,
            frequencyHz: 440.0
        )
        let wav = PCM16WavEncoder.encodeWAV(pcm16Data: pcm, sampleRate: 24_000, channels: 1)

        XCTAssertEqual(wav.count, 44 + pcm.count)
        XCTAssertEqual(String(data: wav[0..<4], encoding: .ascii), "RIFF")
        XCTAssertEqual(String(data: wav[8..<12], encoding: .ascii), "WAVE")
        XCTAssertEqual(String(data: wav[12..<16], encoding: .ascii), "fmt ")
        XCTAssertEqual(String(data: wav[36..<40], encoding: .ascii), "data")

        let sampleRate = readUInt32LE(wav, offset: 24)
        let byteRate = readUInt32LE(wav, offset: 28)
        let dataSize = readUInt32LE(wav, offset: 40)

        XCTAssertEqual(sampleRate, 24_000)
        XCTAssertEqual(byteRate, 48_000)
        XCTAssertEqual(Int(dataSize), pcm.count)
    }

    func testComputeNormalizedRMSHandlesSilenceAndTone() {
        let silence = Data(repeating: 0, count: 1_000)
        XCTAssertEqual(PCM16WavEncoder.computeNormalizedRMS(pcm16Data: silence), 0)

        let tone = PCM16WavEncoder.generateDemoTonePCM16(durationSeconds: 0.1, amplitude: 0.25)
        let level = PCM16WavEncoder.computeNormalizedRMS(pcm16Data: tone)
        XCTAssertGreaterThan(level, 0.3)
        XCTAssertLessThanOrEqual(level, 1.0)
    }

    private func readUInt32LE(_ data: Data, offset: Int) -> UInt32 {
        let slice = data[offset..<(offset + 4)]
        return slice.enumerated().reduce(UInt32(0)) { acc, pair in
            acc | (UInt32(pair.element) << (UInt32(pair.offset) * 8))
        }
    }
}
