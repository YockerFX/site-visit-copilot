import XCTest

final class SettingsUITests: SiteVisitUITestCase {
    override func setUpWithError() throws {
        try super.setUpWithError()
        selectTab("Settings")
        waitFor(app.navigationBars["Test Panel"])
    }

    func testEveryToggleFlips() {
        attachScreenshot(named: "settings")
        for (id, initial) in [
            ("settings.mockBackend", true),
            ("settings.liveVoice", false),
            ("settings.speakReplies", false),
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

    func testMockBackendOffShowsLiveCaptionAndHomeError() {
        let toggle = app.switches["settings.mockBackend"]
        setToggle(toggle, on: false)
        XCTAssertTrue(app.staticTexts["Connecting to live FastAPI teammate server."].exists)

        selectTab("Home")
        // Live server is unreachable under -uitest: Home must say so instead of showing demo data.
        waitFor(element("home.retry"))
        XCTAssertTrue(app.staticTexts["Could not load visits"].exists)

        selectTab("Settings")
        setToggle(app.switches["settings.mockBackend"], on: true)
        selectTab("Home")
        waitFor(element("home.now.open"))
    }

    func testURLFieldsAcceptInput() {
        for id in ["settings.backendURL", "settings.voiceURL"] {
            let field = app.textFields[id]
            waitFor(field)
            scrollIntoView(field)
            field.tap()
            field.clearAndType("http://10.0.0.5:8000")
            XCTAssertEqual(field.value as? String, "http://10.0.0.5:8000")
        }
    }

    func testTokenSaveAndClear() {
        let field = app.secureTextFields["settings.token"]
        waitFor(field)
        scrollIntoView(field)
        XCTAssertFalse(button("settings.saveToken").isEnabled, "Save disabled with empty token")
        typeAndSubmit(field, "ui-test-token")
        waitForEnabled(button("settings.saveToken"))
        tap("settings.saveToken")
        waitForLabel(element("settings.tokenStatus"), contains: "API token saved to Keychain.")
        XCTAssertTrue(app.staticTexts["Saved in Keychain"].exists)

        tap("settings.clearToken")
        waitForLabel(element("settings.tokenStatus"), contains: "API token cleared from Keychain.")
        XCTAssertTrue(app.staticTexts["Not set"].exists)
    }

    func testCheckVoiceServerShowsErrorWithoutHanging() {
        tap("settings.checkVoice")
        // Port 9 refuses connections: expect a visible error well inside the timeout, button usable again.
        let error = app.staticTexts.matching(NSPredicate(format: "label CONTAINS[c] %@", "connect")).firstMatch
        waitFor(error, timeout: 15)
        waitForEnabled(button("settings.checkVoice"))
    }

    func testTestTTSShowsErrorWithoutServer() {
        tap("settings.testTTS")
        // Without a server the result must be visible right here, not only on the Voice AI tab.
        let status = waitFor(element("settings.ttsStatus"), timeout: 15)
        XCTAssertTrue(status.label.hasPrefix("Text-to-speech failed"), status.label)
        waitForEnabled(button("settings.testTTS"))
    }

    func testLanguageAndEnginePickersSelect() {
        tap("settings.lang.en")
        XCTAssertTrue(button("settings.lang.en").isSelected)
        XCTAssertFalse(button("settings.lang.de").isSelected)
        tap("settings.lang.de")
        XCTAssertTrue(button("settings.lang.de").isSelected)

        let engines = app.buttons.matching(NSPredicate(format: "identifier BEGINSWITH %@", "settings.engine."))
        scrollIntoView(engines.firstMatch)
        XCTAssertGreaterThan(engines.count, 1)
        for index in 0..<engines.count {
            let engine = engines.element(boundBy: index)
            scrollIntoView(engine)
            engine.tap()
            XCTAssertTrue(engine.isSelected, "\(engine.identifier) selected after tap")
        }
    }

    func testResetLocalDataClearsCaptureProgress() {
        selectTab("Home")
        startCurrentVisitCapture()
        shootGuidedPhoto()
        tap("capture.saveExit")
        waitForLabel(button("detail.start"), contains: "Continue visit")
        tap("detail.back")
        waitFor(element("home.greeting"))

        selectTab("Settings")
        tap("settings.reset")
        XCTAssertTrue(
            app.staticTexts["Local checklists, photos, and queue reset."].waitForExistence(timeout: timeout)
        )

        selectTab("Home")
        openCurrentVisit()
        let start = button("detail.start")
        waitForEnabled(start)
        XCTAssertEqual(start.label, "Start visit")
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
