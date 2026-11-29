import XCTest

/// Base class for every SiteVisit UI test.
///
/// Each test launches a fresh app with `-uitest`, which resets local storage, settings and
/// the API token, forces the mock backend and points the live URL at a closed port
/// (see `UITestLaunch` in the app). Tests are therefore independent and order-free.
class SiteVisitUITestCase: XCTestCase {
    var app: XCUIApplication!

    /// Generous default for screens that load from the (mock) backend.
    let timeout: TimeInterval = 10

    /// Extra launch environment for a test (e.g. `SITEVISIT_UITEST_OFFLINE=1`). Override per class.
    var launchEnvironment: [String: String] { [:] }

    override func setUpWithError() throws {
        continueAfterFailure = false
        addUIInterruptionMonitor(withDescription: "System permission alert") { alert in
            for label in ["Allow", "OK", "Allow While Using App", "Allow Full Access"] {
                let button = alert.buttons[label]
                if button.exists {
                    button.tap()
                    return true
                }
            }
            return false
        }
        app = XCUIApplication()
        app.launchArguments = ["-uitest"]
        app.launchEnvironment = launchEnvironment
        app.launch()
    }

    override func tearDownWithError() throws {
        if let run = testRun, run.failureCount > 0 || run.unexpectedExceptionCount > 0 {
            attachScreenshot(named: "failure-\(name)")
        }
        app?.terminate()
    }

    // MARK: - Element helpers

    func element(_ identifier: String) -> XCUIElement {
        app.descendants(matching: .any)[identifier].firstMatch
    }

    func button(_ identifier: String) -> XCUIElement {
        app.buttons[identifier].firstMatch
    }

    @discardableResult
    func waitFor(
        _ element: XCUIElement,
        timeout: TimeInterval? = nil,
        file: StaticString = #filePath,
        line: UInt = #line
    ) -> XCUIElement {
        XCTAssertTrue(
            element.waitForExistence(timeout: timeout ?? self.timeout),
            "Timed out waiting for \(element)",
            file: file,
            line: line
        )
        return element
    }

    func waitForDisappearance(
        _ element: XCUIElement,
        timeout: TimeInterval? = nil,
        file: StaticString = #filePath,
        line: UInt = #line
    ) {
        let predicate = NSPredicate(format: "exists == false")
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: element)
        let result = XCTWaiter().wait(for: [expectation], timeout: timeout ?? self.timeout)
        XCTAssertEqual(result, .completed, "Element still visible: \(element)", file: file, line: line)
    }

    /// Waits until `element.label` contains `text` (labels update asynchronously after taps).
    func waitForLabel(
        _ element: XCUIElement,
        contains text: String,
        timeout: TimeInterval? = nil,
        file: StaticString = #filePath,
        line: UInt = #line
    ) {
        let predicate = NSPredicate(format: "label CONTAINS %@", text)
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: element)
        let result = XCTWaiter().wait(for: [expectation], timeout: timeout ?? self.timeout)
        XCTAssertEqual(
            result,
            .completed,
            "Expected label containing '\(text)', got '\(element.exists ? element.label : "<missing>")'",
            file: file,
            line: line
        )
    }

    func tap(_ identifier: String, file: StaticString = #filePath, line: UInt = #line) {
        let target = element(identifier)
        waitFor(target, file: file, line: line)
        scrollIntoView(target)
        target.tap()
    }

    /// Scrolls the frontmost scroll view until `element` is hittable (best effort, bounded).
    func scrollIntoView(_ element: XCUIElement, maxSwipes: Int = 8) {
        var swipes = 0
        while !element.isHittable && swipes < maxSwipes {
            app.swipeUp(velocity: .slow)
            swipes += 1
        }
        var back = 0
        while !element.isHittable && back < maxSwipes {
            app.swipeDown(velocity: .slow)
            back += 1
        }
    }

    func attachScreenshot(named name: String) {
        let attachment = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    // MARK: - Navigation helpers

    func selectTab(_ title: String) {
        let tab = app.tabBars.buttons[title]
        waitFor(tab)
        tab.tap()
    }

    /// Home -> "Open visit" on the Now card (demo-lindenweg).
    func openCurrentVisit() {
        tap("home.now.open")
        waitFor(element("detail.start"))
    }

    /// Home -> Now card -> Start visit; waits for the guided capture screen.
    func startCurrentVisitCapture() {
        openCurrentVisit()
        let start = button("detail.start")
        waitForEnabled(start)
        start.tap()
        waitFor(element("capture.shutter"))
    }

    func waitForEnabled(_ element: XCUIElement, timeout: TimeInterval? = nil, file: StaticString = #filePath, line: UInt = #line) {
        let predicate = NSPredicate(format: "exists == true AND enabled == true")
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: element)
        let result = XCTWaiter().wait(for: [expectation], timeout: timeout ?? self.timeout)
        XCTAssertEqual(result, .completed, "Element not enabled: \(element)", file: file, line: line)
    }

    /// Current "x of N" text of the guided capture header.
    var captureProgressLabel: String {
        element("capture.progress").label
    }

    /// Takes one guided photo and waits for the progress header to move past `previous`.
    func shootGuidedPhoto(file: StaticString = #filePath, line: UInt = #line) {
        let before = captureProgressLabel
        tap("capture.shutter", file: file, line: line)
        let predicate = NSPredicate(format: "label != %@", before)
        let progress = element("capture.progress")
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: progress)
        _ = XCTWaiter().wait(for: [expectation], timeout: timeout)
    }
}
