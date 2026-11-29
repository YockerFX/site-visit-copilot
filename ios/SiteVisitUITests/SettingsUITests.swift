import XCTest

final class SettingsUITests: SiteVisitUITestCase {
    override func setUpWithError() throws {
        try super.setUpWithError()
        selectTab("Settings")
        waitFor(app.navigationBars["Settings"])
    }

    func testEveryToggleFlips() {
        attachScreenshot(named: "settings")
        for (id, initial) in [
            ("settings.mockBackend", true),
            ("settings.framingAssist", false),
            ("settings.simulateOffline", false),
        ] {
            let toggle = app.switches[id]
            waitFor(toggle)
            scrollIntoView(toggle)
            XCTAssertEqual(toggle.value as? String, initial ? "1" : "0", "\(id) initial value")
            setToggle(toggle, on: !initial)
            setToggle(toggle, on: initial)
        }
    }

    func testLiveModeShowsConnectionErrorOnToday() {
        setToggle(app.switches["settings.mockBackend"], on: false)
        waitFor(app.textFields["settings.backendURL"])
        selectTab("Today")
        // Live server is unreachable under -uitest: Today must say so instead of showing demo visits.
        waitFor(element("home.retry"))
        XCTAssertFalse(element("home.now.open").exists, "Demo visits must not linger after switching to live")
        attachScreenshot(named: "today-live-unreachable")

        selectTab("Settings")
        setToggle(app.switches["settings.mockBackend"], on: true)
        selectTab("Today")
        waitFor(element("home.now.open"))
    }

    func testBackendURLAndTokenInLiveMode() {
        setToggle(app.switches["settings.mockBackend"], on: false)
        let url = waitFor(app.textFields["settings.backendURL"])
        url.tap()
        url.clearAndType("http://10.0.0.5:8000")
        XCTAssertEqual(url.value as? String, "http://10.0.0.5:8000")

        let token = waitFor(app.secureTextFields["settings.token"])
        token.tap()
        token.typeText("ui-test-token")
        tap("settings.saveToken")
        waitForLabel(element("settings.connectionStatus"), contains: "Token saved")
        XCTAssertTrue(app.staticTexts["Saved in Keychain"].exists)
    }

    func testTestConnectionShowsErrorWithoutHanging() {
        setToggle(app.switches["settings.mockBackend"], on: false)
        tap("settings.testConnection")
        // Port 9 refuses connections: expect a visible error well inside the timeout, button usable again.
        let status = waitFor(element("settings.connectionStatus"), timeout: 15)
        XCTAssertFalse(status.label.isEmpty)
        waitForEnabled(button("settings.testConnection"))
    }

    func testVoiceLanguagePickerAndExperimentalEngines() {
        let picker = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Voice Language")).firstMatch
        waitFor(picker)
        picker.tap()
        let english = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "English")).firstMatch
        waitFor(english)
        english.tap()
        waitForLabel(picker, contains: "English")

        let disclosure = app.buttons["Experimental On-Device Models"]
        scrollIntoView(disclosure)
        disclosure.tap()
        XCTAssertTrue(app.staticTexts["Active Engine"].waitForExistence(timeout: timeout))
    }

    func testResetLocalCacheClearsCaptureProgress() {
        selectTab("Today")
        startWalkthrough()
        openChecklistMode()
        captureSlotPhoto("roof_overview_1")
        tap("checklist.done")
        waitForLabel(button("detail.start"), contains: "Continue Walkthrough")
        app.navigationBars["Lindenweg 7"].buttons.firstMatch.tap()
        waitFor(element("home.now.open"))

        selectTab("Settings")
        tap("settings.reset")
        waitForLabel(element("settings.statusBanner"), contains: "Local cache cleared")

        selectTab("Today")
        openCurrentVisit()
        let start = button("detail.start")
        waitForEnabled(start)
        XCTAssertEqual(start.label, "Start Walkthrough")
    }
}

extension XCUIElement {
    /// Replaces the text of a focused text field.
    func clearAndType(_ text: String) {
        if let current = value as? String, !current.isEmpty, current != placeholderValue {
            typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: current.count))
        }
        typeText(text)
    }
}
