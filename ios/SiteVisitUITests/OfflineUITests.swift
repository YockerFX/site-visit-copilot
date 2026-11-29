import XCTest

/// "Simulate offline" from launch: capture and finish must show the offline message
/// and keep every photo/note on the device.
final class OfflineUITests: SiteVisitUITestCase {
    override var launchEnvironment: [String: String] { ["SITEVISIT_UITEST_OFFLINE": "1"] }

    func testOfflineFinishShowsOfflineMessageAndKeepsData() {
        startCurrentVisitCapture()
        shootGuidedPhoto()
        let speak = element("capture.speak")
        speak.tap()
        waitForLabel(speak, contains: "Stop voice note")
        speak.tap()
        waitForLabel(speak, contains: "Record voice note")

        finishVisitFromGuidedCapture()
        waitForLabel(element("review.outcome"), contains: "Offline or server unreachable")
        XCTAssertEqual(element("review.counts").label, "1 photos • 1 voice notes captured")
        XCTAssertTrue(element("review.error").exists, "The concrete cause is shown, not only 'offline'")
        attachScreenshot(named: "review-offline")

        tap("review.retry")
        waitForLabel(element("review.outcome"), contains: "Offline or server unreachable")

        tap("review.finishAnyway")
        waitFor(button("forcePass.confirm"))
        XCTAssertTrue(app.staticTexts["Submitting with offline / manual field exception."].exists)
        toggleOn(element("forcePass.confirmToggle"), above: button("forcePass.confirm"))
        tap("forcePass.confirm")

        waitFor(element("submitted.title"))
        waitForLabel(element("submitted.sync"), contains: "Saved offline")
        XCTAssertTrue(app.staticTexts["1 photos and 1 voice notes submitted"].exists)
    }

    func testOfflineVoiceNoteIsSavedLocally() {
        startCurrentVisitCapture()
        let speak = element("capture.speak")
        speak.tap()
        waitForLabel(speak, contains: "Stop voice note")
        speak.tap()
        XCTAssertTrue(
            app.staticTexts["Offline mode — WAV note saved locally for sync."].waitForExistence(timeout: timeout)
        )
    }
}

/// Toggling "Simulate offline" in Settings at runtime has the same effect.
final class OfflineToggleUITests: SiteVisitUITestCase {
    func testSettingsToggleMakesFinishGoOffline() {
        selectTab("Settings")
        setToggle(app.switches["settings.simulateOffline"], on: true)
        selectTab("Home")
        startCurrentVisitCapture()
        shootGuidedPhoto()
        finishVisitFromGuidedCapture()
        waitForLabel(element("review.outcome"), contains: "Offline or server unreachable")
        XCTAssertEqual(element("review.counts").label, "1 photos • 0 voice notes captured")
    }
}
