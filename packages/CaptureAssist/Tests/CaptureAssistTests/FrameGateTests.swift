import XCTest
@testable import CaptureAssist

final class FrameGateTests: XCTestCase {
    private func sample(_ value: UInt8) -> LumaSample {
        return LumaSample(width: 4, height: 4, values: [UInt8](repeating: value, count: 16))
    }

    func testMeanAbsoluteDifference() {
        XCTAssertEqual(sample(0).meanAbsoluteDifference(to: sample(0)) ?? -1, 0, accuracy: 1e-9)
        XCTAssertEqual(sample(0).meanAbsoluteDifference(to: sample(255)) ?? -1, 255, accuracy: 1e-9)
        let other = LumaSample(width: 2, height: 2, values: [0, 0, 0, 0])
        XCTAssertNil(sample(0).meanAbsoluteDifference(to: other))
    }

    func testLumaSampleDownscalesByStride() {
        let img = TestImages.flat(width: 128, height: 64, value: 9)
        let s = img.withUnsafeBufferPointer {
            LumaSample(pixels: $0, width: 128, height: 64, bytesPerRow: 128, targetShortSide: 32)
        }
        XCTAssertEqual(s?.width, 64)
        XCTAssertEqual(s?.height, 32)
        XCTAssertEqual(s?.values.first, 9)
    }

    func testBaselineRate() {
        let gate = FrameGate()
        XCTAssertTrue(gate.decide(sample: sample(10), at: 0).evaluate)
        XCTAssertFalse(gate.decide(sample: sample(10), at: 1.0).evaluate)
        XCTAssertTrue(gate.decide(sample: sample(10), at: 1.4).evaluate)
        XCTAssertEqual(gate.burstCount, 0)
    }

    func testMotionStartsBurstWithFasterRate() {
        let gate = FrameGate()
        XCTAssertTrue(gate.decide(sample: sample(0), at: 0).evaluate)
        let moved = gate.decide(sample: sample(255), at: 0.1)
        XCTAssertFalse(moved.evaluate)
        XCTAssertEqual(moved.motion ?? -1, 255, accuracy: 1e-9)
        XCTAssertTrue(gate.isBursting(at: 0.1))
        XCTAssertEqual(gate.burstCount, 1)
        // 0.7 s later: baseline (1.33 s) would block, burst (0.67 s) passes.
        XCTAssertTrue(gate.decide(sample: sample(255), at: 0.7).evaluate)
        XCTAssertEqual(gate.burstCount, 1)
    }

    func testBurstExpiresAndRateFallsBack() {
        let gate = FrameGate()
        gate.speechStarted(at: 0)
        XCTAssertTrue(gate.decide(sample: nil, at: 0).evaluate)
        XCTAssertTrue(gate.decide(sample: nil, at: 0.7).evaluate)
        XCTAssertTrue(gate.decide(sample: nil, at: 8.2).evaluate)
        XCTAssertFalse(gate.isBursting(at: 8.2))
        XCTAssertFalse(gate.decide(sample: nil, at: 9.0).evaluate)
        XCTAssertTrue(gate.decide(sample: nil, at: 9.6).evaluate)
    }

    func testSpeechStartedDoesNotExtendRunningBurst() {
        let gate = FrameGate()
        gate.speechStarted(at: 0)
        gate.speechStarted(at: 3)
        XCTAssertEqual(gate.burstCount, 1)
        gate.speechStarted(at: 9)
        XCTAssertEqual(gate.burstCount, 2)
    }
}
