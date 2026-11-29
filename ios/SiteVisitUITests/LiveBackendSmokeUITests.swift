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
        waitFor(app.navigationBars["Today"])
        XCTAssertFalse(element("home.retry").waitForExistence(timeout: 5), "Live backend at \(liveURL ?? "-") failed to load visits")
    }

    func testOpenFirstLiveVisitShowsDetail() {
        let open = waitFor(element("home.now.open"), timeout: 20)
        open.tap()
        waitFor(element("detail.start"), timeout: 20)
        waitForEnabled(button("detail.start"), timeout: 20)
    }
}
