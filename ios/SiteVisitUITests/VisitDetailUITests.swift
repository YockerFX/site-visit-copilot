import XCTest

final class VisitDetailUITests: SiteVisitUITestCase {
    func testWatchOutCardVisibleForLindenweg() {
        openCurrentVisit()
        let card = waitFor(element("detail.watchOut"))
        XCTAssertTrue(card.staticTexts["Watch out"].exists)
        XCTAssertTrue(card.staticTexts["Check corrugated garage roof for asbestos"].exists)
        waitFor(element("detail.progress"))
        attachScreenshot(named: "visit-detail")
    }

    func testBackReturnsHome() {
        openCurrentVisit()
        tap("detail.back")
        waitFor(element("home.greeting"))
    }

    func testStartVisitOpensGuidedCaptureAtFirstPhoto() {
        openCurrentVisit()
        let start = button("detail.start")
        waitForEnabled(start)
        XCTAssertEqual(start.label, "Start visit")
        start.tap()
        waitFor(element("capture.shutter"))
        assertProgress("Photo 1 of 8")
        XCTAssertEqual(element("capture.slotTitle").label, "Now: Main Roof Overview")
    }

    func testStartButtonBecomesContinueAfterProgress() {
        startCurrentVisitCapture()
        shootGuidedPhoto()
        tap("capture.saveExit")
        let start = waitFor(button("detail.start"))
        waitForLabel(start, contains: "Continue visit")
        waitForLabel(element("detail.progress"), contains: "1 of")
    }

    func testMicButtonOpensVoiceCopilotTab() {
        openCurrentVisit()
        tap("detail.mic")
        let copilotTab = app.tabBars.buttons["Voice AI"]
        waitFor(copilotTab)
        XCTAssertTrue(copilotTab.isSelected)
        XCTAssertTrue(app.staticTexts["Not connected yet"].waitForExistence(timeout: timeout))
    }
}
