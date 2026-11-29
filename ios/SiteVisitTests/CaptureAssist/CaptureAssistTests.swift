import XCTest
@testable import SiteVisit

final class CaptureAssistTests: XCTestCase {
    func testSharpnessFlatZeroSharpHighAndInvalidDims() {
        let flat = [UInt8](repeating: 128, count: 64 * 64)
        XCTAssertEqual(Sharpness.varianceOfLaplacian(pixels: flat, width: 64, height: 64), 0)

        var checkerboard = [UInt8](repeating: 0, count: 64 * 64)
        for y in 0..<64 {
            for x in 0..<64 {
                checkerboard[y * 64 + x] = ((x + y) % 2 == 0) ? 255 : 0
            }
        }
        let score = Sharpness.varianceOfLaplacian(pixels: checkerboard, width: 64, height: 64, stride: 1)
        XCTAssertGreaterThan(score, 65.0)

        XCTAssertEqual(Sharpness.varianceOfLaplacian(pixels: [1, 2], width: 2, height: 2), 0)
        XCTAssertEqual(Sharpness.autoStride(width: 1920, height: 1080, targetShortSide: 160), 6)
        XCTAssertEqual(Sharpness.autoStride(width: 100, height: 100, targetShortSide: 160), 1)
    }

    func testFrameGateBaselineAndBurstOnMotionAndSpeech() {
        let gate = FrameGate(config: FrameGateConfig(baselineFPS: 0.75, burstFPS: 1.5, burstDuration: 8.0, motionThreshold: 16.0))
        let calm = LumaSample(width: 2, height: 2, values: [100, 100, 100, 100])
        let moved = LumaSample(width: 2, height: 2, values: [200, 200, 200, 200])

        // First frame passes
        XCTAssertTrue(gate.decide(sample: calm, at: 10.0).evaluate)
        // Too soon at baseline (1 / 0.75 = 1.333s)
        XCTAssertFalse(gate.decide(sample: calm, at: 10.8).evaluate)
        // Passes after baseline interval
        XCTAssertTrue(gate.decide(sample: calm, at: 11.4).evaluate)

        // Motion triggers burst (1 / 1.5 = 0.667s)
        let burstDecision = gate.decide(sample: moved, at: 12.2)
        XCTAssertTrue(gate.isBursting(at: 12.2))
        XCTAssertTrue(burstDecision.evaluate)
        XCTAssertEqual(gate.burstCount, 1)

        // Speech during active burst does not extend burst
        gate.speechStarted(at: 15.0)
        XCTAssertEqual(gate.burstCount, 1)
        XCTAssertFalse(gate.isBursting(at: 20.5))

        // Speech after burst ends starts a new burst
        gate.speechStarted(at: 21.0)
        XCTAssertEqual(gate.burstCount, 2)
        XCTAssertTrue(gate.isBursting(at: 21.5))
    }

    func testSharpFrameBufferKeepsBestInsideWindowAndExpiresStale() {
        let buffer = SharpFrameBuffer<String>(window: 3.0)
        buffer.add("low", score: 40, at: 1.0)
        buffer.add("high", score: 120, at: 2.0)
        buffer.add("mid", score: 80, at: 2.5)

        XCTAssertEqual(buffer.best(at: 3.0)?.payload, "high")
        XCTAssertNil(buffer.best(at: 5.5))
    }

    func testCaptureCoachStateMachineAndCameraLostRecovery() {
        let coach = CaptureCoach(
            config: CoachConfig(
                blurThreshold: 65,
                motionThreshold: 16,
                cameraOffAfter: 4.0,
                minGoodFrames: 2,
                saveAfter: 1.0,
                minPhraseInterval: 4.0
            )
        )

        XCTAssertEqual(coach.state, .idle)
        coach.start(at: 10.0)
        XCTAssertEqual(coach.state, .aiming)

        // Blurry frame -> holdStill
        let holdUpdate = coach.ingest(score: 20, motion: 2, at: 10.5)
        XCTAssertEqual(holdUpdate?.state, .holdStill)
        XCTAssertEqual(holdUpdate?.phrase, "Hold still")

        // Two good frames -> sharp
        XCTAssertNil(coach.ingest(score: 90, motion: 2, at: 11.0))
        let sharpUpdate = coach.ingest(score: 95, motion: 1, at: 11.5)
        XCTAssertEqual(sharpUpdate?.state, .sharp)
        XCTAssertEqual(sharpUpdate?.phrase, "Clear")

        // Stay sharp >= 1.0s -> saved
        let savedUpdate = coach.ingest(score: 100, motion: 1, at: 12.6)
        XCTAssertEqual(savedUpdate?.state, .saved)
        XCTAssertEqual(savedUpdate?.phrase, "Saved")

        // Restart and simulate camera loss after 4.0s
        coach.start(at: 20.0)
        XCTAssertNil(coach.tick(at: 23.5))
        let lostUpdate = coach.tick(at: 24.5)
        XCTAssertEqual(lostUpdate?.state, .cameraLost)
        XCTAssertEqual(lostUpdate?.phrase, "Camera feed lost")

        // Frame arrives -> recover to aiming
        let recovered = coach.noteFrameArrived(at: 25.0)
        XCTAssertEqual(recovered?.state, .aiming)
        XCTAssertEqual(recovered?.phrase, "Camera ready")
    }
}
