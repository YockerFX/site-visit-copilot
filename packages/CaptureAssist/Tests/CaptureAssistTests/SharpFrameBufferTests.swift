import XCTest
@testable import CaptureAssist

final class SharpFrameBufferTests: XCTestCase {
    func testKeepsBestWithinWindow() {
        let buf = SharpFrameBuffer<String>(window: 3.0)
        buf.add("a", score: 50, at: 0)
        buf.add("b", score: 120, at: 1)
        buf.add("c", score: 80, at: 2)
        let best = buf.best(at: 2.5)
        XCTAssertEqual(best?.payload, "b")
        XCTAssertEqual(best?.score, 120)
    }

    func testEqualScoreReplacesWithNewer() {
        let buf = SharpFrameBuffer<String>(window: 3.0)
        buf.add("a", score: 100, at: 0)
        buf.add("b", score: 100, at: 1)
        XCTAssertEqual(buf.best(at: 1)?.payload, "b")
    }

    func testOldBestIsDroppedAfterWindow() {
        let buf = SharpFrameBuffer<String>(window: 3.0)
        buf.add("old", score: 200, at: 0)
        XCTAssertNotNil(buf.best(at: 2.9))
        XCTAssertNil(buf.best(at: 3.1))
        // A worse frame after expiry replaces the stale best.
        buf.add("new", score: 10, at: 3.5)
        XCTAssertEqual(buf.best(at: 3.5)?.payload, "new")
    }

    func testResetClears() {
        let buf = SharpFrameBuffer<Int>(window: 3.0)
        buf.add(1, score: 5, at: 0)
        buf.reset()
        XCTAssertNil(buf.best(at: 0))
    }

    func testInjectedClockUsedByDefault() {
        let fake = FakeClock()
        let buf = SharpFrameBuffer<Int>(window: 3.0, clock: fake.clock)
        buf.add(1, score: 9)
        fake.now = 2
        XCTAssertEqual(buf.best()?.payload, 1)
        fake.now = 3.5
        XCTAssertNil(buf.best())
    }
}
