import XCTest
@testable import SiteVisit

final class DisplayCopyTests: XCTestCase {
    func testSentenceCaseLowersWordsButKeepsAcronymsAndDigits() {
        XCTAssertEqual("Meter Cabinet (Open)".reonicSentenceCased, "Meter cabinet (open)")
        XCTAssertEqual("House Connection Box (HAK)".reonicSentenceCased, "House connection box (HAK)")
        XCTAssertEqual("Roof Edge & Material Close-Up".reonicSentenceCased, "Roof edge & material close-up")
        XCTAssertEqual("Pre-1990 Panel".reonicSentenceCased, "Pre-1990 panel")
    }

    func testSentenceCaseIsIdempotent() {
        let once = "Heating System & Boiler Room".reonicSentenceCased
        XCTAssertEqual(once, "Heating system & boiler room")
        XCTAssertEqual(once.reonicSentenceCased, once)
    }

    func testStepLabelNeverExceedsTotal() {
        XCTAssertEqual(GuidedStepPlanner.stepLabel(completed: 0, total: 9), "Step 1 of 9")
        XCTAssertEqual(GuidedStepPlanner.stepLabel(completed: 9, total: 9), "Step 9 of 9")
        XCTAssertEqual(GuidedStepPlanner.stepLabel(completed: 0, total: 0), "Steps")
    }

    func testStatusStripSyncTextDropsTheCount() {
        let strip = VisitStatusStrip(text: "3 of 9 \u{00B7} All saved", systemImage: "checkmark.circle.fill", tone: .saved)
        XCTAssertEqual(strip.syncText, "All saved")
    }

    func testForcePassLabelForAIFalsePositive() {
        XCTAssertEqual(ForcePassReason.aiFalsePositive.label, "Checked on site, AI was wrong")
    }
}
