import XCTest
@testable import SiteVisit

final class GradiumTranscriptionAdapterTests: XCTestCase {
    func testEndpointURLNormalization() throws {
        let healthURL = try GradiumTranscriptionAdapter.endpointURL(
            baseURL: "http://10.6.67.39:8000/",
            path: GradiumVoiceEndpoints.health
        )
        XCTAssertEqual(healthURL.absoluteString, "http://10.6.67.39:8000/health")

        let transcribeURL = try GradiumTranscriptionAdapter.endpointURL(
            baseURL: "https://voice.example.com/proxy/",
            path: GradiumVoiceEndpoints.transcribe
        )
        XCTAssertEqual(transcribeURL.absoluteString, "https://voice.example.com/proxy/api/voice/transcribe")

        XCTAssertThrowsError(
            try GradiumTranscriptionAdapter.endpointURL(baseURL: "not-a-url", path: GradiumVoiceEndpoints.health)
        ) { error in
            XCTAssertEqual(error as? VoiceServiceError, .invalidBaseURL("not-a-url"))
        }
    }

    func testDecodeHealthFixture() throws {
        let data = try loadFixture("gradium_health")
        let dto = try JSONDecoder().decode(VoiceHealthDTO.self, from: data)
        let status = GradiumTranscriptionAdapter.mapHealth(dto)
        XCTAssertTrue(status.isHealthy)
        XCTAssertEqual(status.engine, "gradium-sdk")
    }

    func testDecodeTranscribeFixture() throws {
        let data = try loadFixture("gradium_transcribe_response")
        let dto = try JSONDecoder().decode(TranscribeResponseDTO.self, from: data)
        let result = GradiumTranscriptionAdapter.mapTranscribe(dto)

        XCTAssertEqual(
            result.text,
            "Kunde möchte eine Wärmepumpe. Zählerschrank hat alte Schraubsicherungen."
        )
        XCTAssertEqual(result.language, "de")
        XCTAssertEqual(result.durationMs, 4_600)
        XCTAssertEqual(result.frameCount, 58)
        XCTAssertEqual(result.trimmedFrames, 4)
        XCTAssertEqual(result.residency, "region=eu")
        XCTAssertEqual(result.engine, "gradium-sdk")
        XCTAssertEqual(result.segments.count, 2)
        XCTAssertEqual(result.segments[0].speaker, "consultant")
        XCTAssertEqual(result.segments[0].startSeconds, 0.0)
        XCTAssertEqual(result.segments[0].stopSeconds, 2.4)
        XCTAssertEqual(result.segments[1].text, "Zählerschrank hat alte Schraubsicherungen.")
    }

    func testHTTPStatusErrorMapping() {
        let detailBody = Data("{\"detail\":\"Invalid audio format\"}".utf8)
        XCTAssertNil(GradiumTranscriptionAdapter.mapHTTPStatus(200, body: Data()))
        XCTAssertEqual(
            GradiumTranscriptionAdapter.mapHTTPStatus(400, body: detailBody),
            .badRequest("Invalid audio format")
        )
        XCTAssertEqual(
            GradiumTranscriptionAdapter.mapHTTPStatus(401, body: detailBody),
            .unauthorized
        )
        XCTAssertEqual(
            GradiumTranscriptionAdapter.mapHTTPStatus(413, body: Data()),
            .payloadTooLarge
        )
        XCTAssertEqual(
            GradiumTranscriptionAdapter.mapHTTPStatus(502, body: detailBody),
            .upstreamFailure("Invalid audio format")
        )
        XCTAssertEqual(
            GradiumTranscriptionAdapter.mapHTTPStatus(503, body: detailBody),
            .serverNotConfigured("Invalid audio format")
        )
    }

    func testBuildMultipartTranscribeBodyContainsExpectedFields() throws {
        let wav = PCM16WavEncoder.encodeWAV(
            pcm16Data: PCM16WavEncoder.generateDemoTonePCM16(durationSeconds: 0.08),
            sampleRate: 24_000,
            channels: 1
        )
        let body = GradiumTranscriptionAdapter.buildMultipartTranscribeBody(
            wavData: wav,
            filename: "visit_note.wav",
            language: "de",
            speaker: "consultant",
            sampleRate: 24_000,
            channels: 1,
            trimSilence: true,
            boundary: "TESTBOUNDARY"
        )
        let text = String(decoding: body, as: UTF8.self)
        XCTAssertTrue(text.contains("--TESTBOUNDARY\r\n"))
        XCTAssertTrue(text.contains("name=\"audio\"; filename=\"visit_note.wav\""))
        XCTAssertTrue(text.contains("Content-Type: audio/wav"))
        XCTAssertTrue(text.contains("name=\"language\"\r\n\r\nde"))
        XCTAssertTrue(text.contains("name=\"speaker\"\r\n\r\nconsultant"))
        XCTAssertTrue(text.contains("name=\"sample_rate\"\r\n\r\n24000"))
        XCTAssertTrue(text.contains("name=\"channels\"\r\n\r\n1"))
        XCTAssertTrue(text.contains("name=\"trim_silence\"\r\n\r\ntrue"))
        XCTAssertTrue(text.contains("--TESTBOUNDARY--"))
    }

    private func loadFixture(_ name: String) throws -> Data {
        if let bundleURL = Bundle(for: Self.self).url(forResource: name, withExtension: "json") {
            return try Data(contentsOf: bundleURL)
        }
        let fallbackURL = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .appendingPathComponent("Fixtures")
            .appendingPathComponent("\(name).json")
        return try Data(contentsOf: fallbackURL)
    }
}
