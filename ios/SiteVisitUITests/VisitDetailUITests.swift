import XCTest

final class VisitDetailUITests: SiteVisitUITestCase {
    func testOverviewShowsRegionalChecksForLindenweg() {
        openCurrentVisit()
        let checks = app.staticTexts["Check corrugated garage roof for asbestos"]
        scrollIntoView(checks)
        XCTAssertTrue(checks.waitForExistence(timeout: timeout))
        attachScreenshot(named: "visit-detail")
    }

    func testSectionPickerSwitchesOverviewChecklistPhotos() {
        openCurrentVisit()
        let picker = waitFor(element("detail.sections"))
        picker.buttons["Checklist"].tap()
        waitFor(element("checklist.slot.roof_overview_1"))
        attachScreenshot(named: "visit-detail-checklist")
        picker.buttons["Photos"].tap()
        XCTAssertTrue(app.staticTexts["Main Roof Overview"].waitForExistence(timeout: timeout),
                      "Photos tab lists the missing required photo slots")
        attachScreenshot(named: "visit-detail-photos")
        picker.buttons["Overview"].tap()
        waitFor(element("detail.start"))
    }

    func testStartWalkthroughOpensCameraAndCloseReturns() {
        openCurrentVisit()
        let start = button("detail.start")
        waitForEnabled(start)
        XCTAssertEqual(start.label, "Start Walkthrough")
        start.tap()
        waitFor(element("walk.shutter"))
        XCTAssertFalse(app.tabBars.firstMatch.isHittable, "Walkthrough is full screen")
        attachScreenshot(named: "walkthrough")
        tap("walk.close")
        waitFor(element("detail.start"))
    }

    func testStartBecomesContinueAfterSlotPhoto() {
        startWalkthrough()
        openChecklistMode()
        captureSlotPhoto("roof_overview_1")
        tap("checklist.done")
        let start = waitFor(button("detail.start"))
        waitForLabel(start, contains: "Continue Walkthrough")
    }

    func testReviewButtonOpensReadinessCheckAfterProgress() {
        startWalkthrough()
        openChecklistMode()
        captureSlotPhoto("roof_overview_1")
        tap("checklist.done")
        let review = waitFor(button("detail.review"))
        waitForEnabled(review)
        review.tap()
        waitFor(element("review.outcome"), timeout: 20)
    }
}
