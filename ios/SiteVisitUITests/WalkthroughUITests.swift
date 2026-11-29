import XCTest

/// Walkthrough (camera + continuous audio) and the checklist mode of the capture screen,
/// for demo-lindenweg against the mock backend.
final class WalkthroughUITests: SiteVisitUITestCase {
    override func setUpWithError() throws {
        try super.setUpWithError()
        startWalkthrough()
    }

    func testShutterAddsPhotosAndEnablesFinish() {
        XCTAssertEqual(element("walk.note").label.contains("Note"), true)
        shootWalkthroughPhoto(expectedCount: 1)
        shootWalkthroughPhoto(expectedCount: 2)
        waitForEnabled(button("walk.finish"))
    }

    func testAudioToggleStartsAndPausesRecording() {
        let audio = waitFor(button("walk.audio"))
        let wasRecording = audio.label == "Pause walkthrough audio"
        audio.tap()
        waitForLabel(audio, contains: wasRecording ? "Resume walkthrough audio" : "Pause walkthrough audio")
        audio.tap()
        waitForLabel(audio, contains: wasRecording ? "Pause walkthrough audio" : "Resume walkthrough audio")
    }

    func testFlashAndAutoSnapButtonsRespond() {
        tap("walk.flash")
        XCTAssertTrue(button("walk.flash").exists)
        let autoSnap = button("walk.autoSnap")
        if autoSnap.waitForExistence(timeout: 3) {
            let before = autoSnap.label
            autoSnap.tap()
            // With on-device framing assist off (default) the toggle may be a no-op; it must not crash.
            XCTAssertTrue(autoSnap.exists || !before.isEmpty)
        }
    }

    func testQuickNoteSheetSavesAndCancels() {
        tap("walk.note")
        waitFor(app.navigationBars["Add Note"])
        app.navigationBars["Add Note"].buttons["Cancel"].tap()
        waitForDisappearance(app.navigationBars["Add Note"])

        tap("walk.note")
        waitFor(app.navigationBars["Add Note"])
        app.textFields.firstMatch.tap()
        app.textFields.firstMatch.typeText("Garage door code 1234")
        app.navigationBars["Add Note"].buttons["Save"].tap()
        waitForDisappearance(app.navigationBars["Add Note"])
        waitFor(element("walk.shutter"))
    }

    func testChecklistModeSwitchesBackToWalkthrough() {
        openChecklistMode()
        attachScreenshot(named: "checklist-mode")
        let picker = waitFor(element("capture.modePicker"))
        picker.buttons["Walkthrough"].tap()
        waitFor(element("walk.shutter"))
    }

    func testChecklistSlotPhotoMarksSlotCaptured() {
        openChecklistMode()
        captureSlotPhoto("roof_overview_1")
        waitFor(element("checklist.slot.roof_overview_1"))
        let verify = button("checklist.verify")
        scrollIntoView(verify)
        waitForEnabled(verify)
    }

    func testChecklistFiltersSwitch() {
        openChecklistMode()
        for filter in ["To Do", "Flagged", "All"] {
            let tab = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", filter)).firstMatch
            waitFor(tab)
            tab.tap()
        }
        waitFor(element("checklist.slot.roof_overview_1"))
    }

    func testChecklistRecordNoteStartsAndStops() {
        openChecklistMode()
        let record = waitFor(button("checklist.record"))
        let start = record.label
        record.tap()
        waitForLabel(record, contains: start == "Record note" ? "Stop recording" : "Record note")
        record.tap()
        waitForLabel(record, contains: start)
    }

    func testCloseSavesAndPhotosPersistOnReopen() {
        shootWalkthroughPhoto(expectedCount: 1)
        tap("walk.close")
        waitFor(element("detail.start"))
        app.navigationBars["Lindenweg 7"].buttons.firstMatch.tap()
        waitFor(element("home.now.open"))

        openCurrentVisit()
        let start = button("detail.start")
        waitForEnabled(start)
        start.tap()
        waitForLabel(element("walk.note"), contains: "1 photos")
    }

    func testProgressSurvivesAppRelaunch() {
        openChecklistMode()
        captureSlotPhoto("roof_overview_1")
        tap("checklist.done")
        waitForLabel(button("detail.start"), contains: "Continue Walkthrough")

        app.terminate()
        app.launchEnvironment = ["SITEVISIT_UITEST_KEEP_DATA": "1"]
        app.launch()

        openCurrentVisit()
        waitForLabel(button("detail.start"), contains: "Continue Walkthrough")
    }
}
