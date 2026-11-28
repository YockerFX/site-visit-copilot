import XCTest
@testable import CaptureAssist

final class CaptureCoachTests: XCTestCase {
    private let sharpScore = 200.0
    private let blurScore = 10.0

    private func makeCoach() -> (CaptureCoach, FakeClock, () -> [CaptureUpdate]) {
        let fake = FakeClock()
        let coach = CaptureCoach(clock: fake.clock)
        var seen = [CaptureUpdate]()
        coach.onUpdate = { seen.append($0) }
        return (coach, fake, { seen })
    }

    func testStartMovesIdleToAimingSilently() {
        let (coach, _, _) = makeCoach()
        XCTAssertEqual(coach.state, .idle)
        let u = coach.start(at: 0)
        XCTAssertEqual(u.state, .aiming)
        XCTAssertNil(u.phrase)
    }

    func testFramesAreIgnoredWhileIdle() {
        let (coach, _, _) = makeCoach()
        XCTAssertNil(coach.ingest(score: blurScore, motion: 0, at: 0))
        XCTAssertEqual(coach.state, .idle)
    }

    func testBlurryFrameSaysHoldStill() {
        let (coach, _, _) = makeCoach()
        coach.start(at: 0)
        let u = coach.ingest(score: blurScore, motion: 0, at: 0.2)
        XCTAssertEqual(u?.state, .holdStill)
        XCTAssertEqual(u?.phrase, "Ruhig halten")
    }

    func testMotionAloneAlsoSaysHoldStill() {
        let (coach, _, _) = makeCoach()
        coach.start(at: 0)
        let u = coach.ingest(score: sharpScore, motion: 50, at: 0.2)
        XCTAssertEqual(u?.state, .holdStill)
        XCTAssertEqual(u?.phrase, "Ruhig halten")
    }

    func testFullFlowToSaved() {
        let (coach, _, seen) = makeCoach()
        coach.start(at: 0)
        _ = coach.ingest(score: blurScore, motion: 0, at: 0.2)
        XCTAssertNil(coach.ingest(score: sharpScore, motion: 1, at: 0.4))
        let sharp = coach.ingest(score: sharpScore, motion: 1, at: 0.6)
        XCTAssertEqual(sharp?.state, .sharp)
        XCTAssertEqual(sharp?.phrase, "Scharf")
        XCTAssertNil(coach.ingest(score: sharpScore, motion: 1, at: 1.0))
        let saved = coach.ingest(score: sharpScore, motion: 1, at: 1.7)
        XCTAssertEqual(saved?.state, .saved)
        XCTAssertEqual(saved?.phrase, "Gespeichert")
        XCTAssertEqual(seen().map { $0.state }, [.aiming, .holdStill, .sharp, .saved])
        // saved is terminal until start() is called again
        XCTAssertNil(coach.ingest(score: blurScore, motion: 99, at: 2.0))
        XCTAssertEqual(coach.state, .saved)
    }

    func testLosingSharpnessBeforeSaveGoesBackToHoldStill() {
        let (coach, _, _) = makeCoach()
        coach.start(at: 0)
        _ = coach.ingest(score: sharpScore, motion: 0, at: 0.1)
        _ = coach.ingest(score: sharpScore, motion: 0, at: 0.2)
        XCTAssertEqual(coach.state, .sharp)
        let u = coach.ingest(score: blurScore, motion: 0, at: 0.5)
        XCTAssertEqual(u?.state, .holdStill)
    }

    func testHoldStillPhraseIsDebounced() {
        let (coach, _, _) = makeCoach()
        coach.start(at: 0)
        XCTAssertEqual(coach.ingest(score: blurScore, motion: 0, at: 0.0)?.phrase, "Ruhig halten")
        _ = coach.ingest(score: sharpScore, motion: 0, at: 0.2)
        _ = coach.ingest(score: sharpScore, motion: 0, at: 0.4)
        XCTAssertEqual(coach.state, .sharp)
        // Back to holdStill 0.6 s after the first phrase: state changes, no phrase.
        let quiet = coach.ingest(score: blurScore, motion: 0, at: 0.6)
        XCTAssertEqual(quiet?.state, .holdStill)
        XCTAssertNil(quiet?.phrase)
        // Repeated bad frames in the same state produce no update at all.
        XCTAssertNil(coach.ingest(score: blurScore, motion: 0, at: 0.8))
        // After the debounce interval the phrase is spoken again.
        _ = coach.ingest(score: sharpScore, motion: 0, at: 4.5)
        _ = coach.ingest(score: sharpScore, motion: 0, at: 4.6)
        let again = coach.ingest(score: blurScore, motion: 0, at: 4.8)
        XCTAssertEqual(again?.phrase, "Ruhig halten")
    }

    func testCameraLostAfterNSecondsWithoutFrames() {
        let (coach, _, _) = makeCoach()
        coach.start(at: 0)
        _ = coach.ingest(score: blurScore, motion: 0, at: 1.0)
        XCTAssertNil(coach.tick(at: 4.9))
        let lost = coach.tick(at: 5.1)
        XCTAssertEqual(lost?.state, .cameraLost)
        XCTAssertEqual(lost?.phrase, "Kamera ist aus")
        XCTAssertNil(coach.tick(at: 6.0))
    }

    func testNoteFrameArrivedKeepsCameraAliveBetweenGatedFrames() {
        let (coach, _, _) = makeCoach()
        coach.start(at: 0)
        for t in stride(from: 1.0, through: 9.0, by: 1.0) {
            _ = coach.noteFrameArrived(at: t)
            XCTAssertNil(coach.tick(at: t + 0.5))
        }
        XCTAssertEqual(coach.state, .aiming)
    }

    func testRecoveryFromCameraLost() {
        let (coach, _, _) = makeCoach()
        coach.start(at: 0)
        _ = coach.tick(at: 5.0)
        XCTAssertEqual(coach.state, .cameraLost)
        let back = coach.noteFrameArrived(at: 6.0)
        XCTAssertEqual(back?.state, .aiming)
        XCTAssertEqual(back?.phrase, "Kamera ist wieder da")
    }

    func testCameraLostNotReportedWhenSavedOrIdle() {
        let (coach, _, _) = makeCoach()
        XCTAssertNil(coach.tick(at: 100))
        coach.start(at: 0)
        _ = coach.ingest(score: sharpScore, motion: 0, at: 0.1)
        _ = coach.ingest(score: sharpScore, motion: 0, at: 0.2)
        _ = coach.ingest(score: sharpScore, motion: 0, at: 1.5)
        XCTAssertEqual(coach.state, .saved)
        XCTAssertNil(coach.tick(at: 100))
    }

    func testDefaultClockInjection() {
        let (coach, fake, _) = makeCoach()
        fake.now = 10
        coach.start()
        fake.now = 20
        XCTAssertEqual(coach.tick()?.state, .cameraLost)
    }
}
