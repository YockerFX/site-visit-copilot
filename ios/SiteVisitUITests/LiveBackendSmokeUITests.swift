import XCTest

/// Optional smoke test against a real backend. Skipped unless the runner gets a URL:
///
///     TEST_RUNNER_SITEVISIT_UITEST_LIVE_URL=http://127.0.0.1:8000 \
///     TEST_RUNNER_SITEVISIT_UITEST_TOKEN=<API_TOKEN> \
///     ./ios/cli uitest --only LiveBackendSmokeUITests
///
/// (xcodebuild forwards TEST_RUNNER_* variables to the test runner without the prefix.)
final class LiveBackendSmokeUITests: SiteVisitUITestCase {
    private var liveURL: String? {
        ProcessInfo.processInfo.environment["SITEVISIT_UITEST_LIVE_URL"].flatMap { $0.isEmpty ? nil : $0 }
    }

    override var launchEnvironment: [String: String] {
        var env: [String: String] = [:]
        let runner = ProcessInfo.processInfo.environment
        env["SITEVISIT_UITEST_LIVE_URL"] = runner["SITEVISIT_UITEST_LIVE_URL"]
        env["SITEVISIT_UITEST_TOKEN"] = runner["SITEVISIT_UITEST_TOKEN"]
        return env
    }

    override func setUpWithError() throws {
        guard ProcessInfo.processInfo.environment["SITEVISIT_UITEST_LIVE_URL"]?.isEmpty == false else {
            throw XCTSkip("Set TEST_RUNNER_SITEVISIT_UITEST_LIVE_URL to run the live backend smoke test.")
        }
        try super.setUpWithError()
    }

    func testHomeLoadsVisitsFromLiveBackend() {
        waitFor(element("home.greeting"))
        XCTAssertFalse(element("home.retry").waitForExistence(timeout: 5), "Live backend at \(liveURL ?? "-") failed to load visits")
    }

    func testVoiceCopilotLoadsVisitAndOpensChecklist() {
        selectTab("Voice AI")
        XCTAssertFalse(app.staticTexts["Not connected yet"].exists, "Token missing: set TEST_RUNNER_SITEVISIT_UITEST_TOKEN")
        waitFor(element("copilot.fullChecklist"), timeout: 20)
        tap("copilot.fullChecklist")
        XCTAssertTrue(app.staticTexts["Hide list"].waitForExistence(timeout: timeout))
        if element("copilot.skip").exists {
            let before = element("copilot.nextTitle").label
            tap("copilot.skip")
            waitForLabel(element("copilot.nextTitle"), contains: "")
            XCTAssertNotEqual(element("copilot.nextTitle").label, before)
        }
        XCTAssertTrue(button("copilot.talk").exists)
    }
}
