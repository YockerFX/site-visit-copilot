import XCTest

/// Guided capture for demo-lindenweg: 8 photo slots in 4 zones
/// (Roof 2, Electrical 3, Heating 2, Outdoor 1). The roof zone also has a required
/// choice item, so leaving it always raises the zone check unless that is answered.
final class GuidedCaptureUITests: SiteVisitUITestCase {
    override func setUpWithError() throws {
        try super.setUpWithError()
        startCurrentVisitCapture()
    }

    func testShutterAssignsPhotoToSlotAndAdvances() {
        assertProgress("Photo 1 of 8")
        attachScreenshot(named: "guided-capture")
        shootGuidedPhoto()
        assertProgress("Photo 2 of 8")
        XCTAssertTrue(app.staticTexts["Saved: Main Roof Overview"].exists)

        // The photo landed in the right slot: the all-items list shows it as captured.
        tap("capture.allItems")
        tap("capture.mode.manual")
        waitFor(element("manual.submit"))
        waitForLabel(element("manual.submit"), contains: "1 photos")
    }

    func testSkipAdvancesWithinZone() {
        XCTAssertEqual(element("capture.skip").label, "Skip")
        skipGuidedSlot()
        assertProgress("Photo 2 of 8")
        XCTAssertEqual(element("capture.slotTitle").label, "Now: Roof Edge & Material Close-Up")
    }

    func testSpeakStartsAndStopsVoiceNote() {
        let speak = waitFor(element("capture.speak"))
        XCTAssertEqual(speak.label, "Record voice note")
        speak.tap()
        waitForLabel(speak, contains: "Stop voice note")
        XCTAssertTrue(app.staticTexts["Listening — tap Stop when done"].exists)
        speak.tap()
        waitForLabel(speak, contains: "Record voice note")

        tap("capture.allItems")
        tap("capture.mode.manual")
        waitForLabel(element("manual.submit"), contains: "1 notes")
    }

    func testZoneCheckGoBackReturnsToMissingPhoto() {
        skipGuidedSlot()
        skipGuidedSlot()
        let title = waitFor(element("zoneCheck.title"))
        XCTAssertEqual(title.label, "Before you leave Roof & Exterior: still missing")
        XCTAssertTrue(app.staticTexts["Main Roof Overview"].exists)
        XCTAssertTrue(app.staticTexts["Roof Covering Material"].exists)
        attachScreenshot(named: "zone-check")
        tap("zoneCheck.goBack")
        waitForDisappearance(title)
        assertProgress("Photo 1 of 8")
    }

    func testZoneCheckContinueAnywayMovesToNextZone() {
        skipGuidedSlot()
        skipGuidedSlot()
        waitFor(element("zoneCheck.title"))
        tap("zoneCheck.continue")
        waitForDisappearance(element("zoneCheck.title"))
        assertProgress("Photo 3 of 8")
        XCTAssertEqual(element("capture.slotTitle").label, "Now: Meter Cabinet (Open)")
    }

    func testZoneCheckGoBackOpensListWhenOnlyAnswersMissing() {
        shootGuidedPhoto()
        shootGuidedPhoto()
        waitFor(element("zoneCheck.title"))
        XCTAssertTrue(app.staticTexts["Roof Covering Material"].exists)
        tap("zoneCheck.goBack")
        // Only the choice item is missing, which lives in the full item list.
        waitFor(element("capture.guided"))
    }

    func testAllItemsTogglesListAndModesAndGuidedReturns() {
        tap("capture.allItems")
        waitFor(element("capture.guided"))
        XCTAssertTrue(button("capture.mode.auto").isSelected, "Visit starts in Auto mode")

        tap("capture.mode.manual")
        waitFor(element("manual.submit"))
        XCTAssertTrue(button("capture.mode.manual").isSelected)
        attachScreenshot(named: "all-items-manual")

        tap("capture.mode.auto")
        waitForDisappearance(element("manual.submit"))
        XCTAssertTrue(button("capture.mode.auto").isSelected)
        attachScreenshot(named: "all-items-auto")

        tap("capture.overview")
        waitFor(app.navigationBars["Visit Checklist"])
        app.navigationBars["Visit Checklist"].buttons["Done"].tap()
        waitForDisappearance(app.navigationBars["Visit Checklist"])

        tap("capture.guided")
        waitFor(element("capture.shutter"))
        assertProgress("Photo 1 of 8")
    }

    func testAutoModeSimulatedSnapAddsPhoto() {
        tap("capture.allItems")
        waitFor(element("capture.guided"))
        tap("Simulate Auto-Snap")
        tap("capture.mode.manual")
        waitForLabel(element("manual.submit"), contains: "1 photos")
        tap("capture.guided")
        // The auto photo filled the first pending slot, so guided capture moves on.
        assertProgress("Photo 2 of 8")
    }

    func testSaveAndExitReturnsToDetailAndProgressPersists() {
        shootGuidedPhoto()
        assertProgress("Photo 2 of 8")
        tap("capture.saveExit")
        waitFor(element("detail.start"))

        // Leave the visit completely, then come back.
        tap("detail.back")
        waitFor(element("home.greeting"))
        openCurrentVisit()
        let start = button("detail.start")
        waitForLabel(start, contains: "Continue visit")
        waitForEnabled(start)
        start.tap()
        waitFor(element("capture.shutter"))
        assertProgress("Photo 2 of 8")
    }

    func testProgressSurvivesAppRelaunch() {
        shootGuidedPhoto()
        assertProgress("Photo 2 of 8")
        tap("capture.saveExit")
        waitFor(element("detail.start"))

        app.terminate()
        app.launchEnvironment = ["SITEVISIT_UITEST_KEEP_DATA": "1"]
        app.launch()

        openCurrentVisit()
        let start = button("detail.start")
        waitForLabel(start, contains: "Continue visit")
        waitForEnabled(start)
        start.tap()
        assertProgress("Photo 2 of 8")
    }
}
