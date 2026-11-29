import XCTest

/// Voice AI tab without a backend (default -uitest state: no token, live URL unreachable).
/// Loading a visit, push-to-talk, replay and skip need the live backend: see LiveBackendSmokeUITests.
final class VoiceCopilotUITests: SiteVisitUITestCase {
    override func setUpWithError() throws {
        try super.setUpWithError()
        selectTab("Voice AI")
    }

    func testSetupBannerOpensSettings() {
        waitFor(app.staticTexts["Not connected yet"])
        attachScreenshot(named: "voice-copilot-offline")
        tap("copilot.openSettings")
        waitFor(app.navigationBars["Test Panel"])
        XCTAssertTrue(app.tabBars.buttons["Settings"].isSelected)
    }

    func testLoadVisitWithoutServerShowsDismissibleError() {
        let error = waitFor(element("copilot.error"))
        XCTAssertFalse(error.label.isEmpty)
        tap("copilot.dismissError")
        waitForDisappearance(error)

        tap("copilot.loadVisit")
        waitFor(element("copilot.error"), timeout: 15)
        // No eternal spinner: the empty state with its button is back.
        waitFor(element("copilot.loadVisit"))
        XCTAssertFalse(app.staticTexts["Loading visit…"].exists)
    }

    func testHandsFreeToggleSwitchesMode() {
        let toggle = waitFor(button("copilot.handsFree"))
        XCTAssertEqual(toggle.label, "Push-to-Talk")
        toggle.tap()
        waitForLabel(toggle, contains: "Hands-Free On")
        toggle.tap()
        waitForLabel(toggle, contains: "Push-to-Talk")
    }

    func testTokenWithoutServerHidesSetupBannerButShowsError() {
        tap("copilot.openSettings")
        let field = app.secureTextFields["settings.token"]
        waitFor(field)
        scrollIntoView(field)
        typeAndSubmit(field, "ui-test-token")
        tap("settings.saveToken")
        waitForLabel(element("settings.tokenStatus"), contains: "saved")

        selectTab("Voice AI")
        XCTAssertTrue(app.tabBars.buttons["Voice AI"].isSelected)
        waitForDisappearance(app.staticTexts["Not connected yet"])
        tap("copilot.loadVisit")
        waitFor(element("copilot.error"), timeout: 15)
        waitFor(element("copilot.loadVisit"))
    }
}

final class ScheduleUITests: SiteVisitUITestCase {
    func testScheduleListsVisitsAndOpensOne() {
        selectTab("Schedule")
        waitFor(element("schedule.visit.demo-lindenweg"))
        XCTAssertTrue(element("schedule.visit.demo-sonnenallee").exists)
        XCTAssertTrue(element("schedule.visit.demo-neubauweg").exists)
        XCTAssertTrue(app.staticTexts["In Progress"].exists || app.staticTexts["In progress"].exists)
        attachScreenshot(named: "schedule")

        tap("schedule.visit.demo-sonnenallee")
        waitFor(element("detail.address"))
        XCTAssertEqual(element("detail.address").label, "Sonnenallee 12")
        tap("detail.back")
        waitFor(element("schedule.visit.demo-lindenweg"))
    }
}

final class TabBarUITests: SiteVisitUITestCase {
    func testEveryTabReachableAndSelected() {
        let expectations: [(String, XCUIElement)] = [
            ("Voice AI", app.navigationBars.firstMatch),
            ("Schedule", element("schedule.visit.demo-lindenweg")),
            ("Settings", app.navigationBars["Test Panel"]),
            ("Home", element("home.greeting")),
        ]
        for (title, marker) in expectations {
            selectTab(title)
            waitFor(marker)
            XCTAssertTrue(app.tabBars.buttons[title].isSelected, "\(title) tab selected")
            for other in expectations.map(\.0) where other != title {
                XCTAssertFalse(app.tabBars.buttons[other].isSelected, "\(other) not selected while on \(title)")
            }
        }
    }

    func testHomeStackSurvivesTabSwitch() {
        openCurrentVisit()
        // The visit screen hides the tab bar; go back, switch tabs, and return to Home's root.
        tap("detail.back")
        selectTab("Schedule")
        selectTab("Home")
        waitFor(element("home.greeting"))
    }
}
