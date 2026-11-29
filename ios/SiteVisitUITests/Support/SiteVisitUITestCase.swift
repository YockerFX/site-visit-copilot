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

    /// Scrolls until `target` sits fully above `bar` (a sticky bottom action bar).
    /// `isHittable` alone is not enough: SwiftUI reports elements behind a safeAreaInset bar as hittable.
    func reveal(_ target: XCUIElement, above bar: XCUIElement, maxDrags: Int = 12) {
        waitFor(target)
        guard bar.exists else {
            scrollIntoView(target)
            return
        }
        let from = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.6))
        let upTo = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.4))
        var drags = 0
        while target.frame.maxY > bar.frame.minY - 8 && drags < maxDrags {
            from.press(forDuration: 0.05, thenDragTo: upTo)
            drags += 1
        }
        drags = 0
        while target.frame.minY < 120 && drags < maxDrags {
            upTo.press(forDuration: 0.05, thenDragTo: from)
            drags += 1
        }
    }

    /// SwiftUI toggles with long labels: tap the switch end of the row, not the label.
    func setToggle(
        _ toggle: XCUIElement,
        on: Bool,
        above bar: XCUIElement? = nil,
        file: StaticString = #filePath,
        line: UInt = #line
    ) {
        waitFor(toggle, file: file, line: line)
        if let bar {
            reveal(toggle, above: bar)
        } else {
            scrollIntoView(toggle)
        }
        let wanted = on ? "1" : "0"
        if (toggle.value as? String) == wanted { return }
        let knob = toggle.switches.firstMatch.exists ? toggle.switches.firstMatch : toggle
        knob.coordinate(withNormalizedOffset: CGVector(dx: 0.9, dy: 0.5)).tap()
        let predicate = NSPredicate(format: "value == %@", wanted)
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: toggle)
        XCTAssertEqual(XCTWaiter().wait(for: [expectation], timeout: timeout), .completed,
                       "Toggle \(toggle) did not switch to \(wanted)", file: file, line: line)
    }

    func toggleOn(_ toggle: XCUIElement, above bar: XCUIElement? = nil, file: StaticString = #filePath, line: UInt = #line) {
        setToggle(toggle, on: true, above: bar, file: file, line: line)
    }

    /// Types into a focused single-line field and submits, which also dismisses the keyboard.
    func typeAndSubmit(_ field: XCUIElement, _ text: String) {
        field.tap()
        field.typeText(text + "\n")
        if app.keyboards.firstMatch.exists {
            _ = waitForKeyboardToHide()
        }
    }

    @discardableResult
    func waitForKeyboardToHide() -> Bool {
        let predicate = NSPredicate(format: "exists == false")
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: app.keyboards.firstMatch)
        return XCTWaiter().wait(for: [expectation], timeout: 3) == .completed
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

    /// Takes one guided photo and waits until the flow reacts: next slot, zone check, or "All photos done".
    func shootGuidedPhoto(file: StaticString = #filePath, line: UInt = #line) {
        advanceGuided(using: "capture.shutter", file: file, line: line)
    }

    /// Taps Skip/Next and waits until the flow reacts.
    func skipGuidedSlot(file: StaticString = #filePath, line: UInt = #line) {
        advanceGuided(using: "capture.skip", file: file, line: line)
    }

    private func advanceGuided(using identifier: String, file: StaticString, line: UInt) {
        let before = captureProgressLabel
        tap(identifier, file: file, line: line)
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if element("zoneCheck.title").exists || element("capture.allDone").exists { return }
            let progress = element("capture.progress")
            if progress.exists && progress.label != before { return }
            RunLoop.current.run(until: Date().addingTimeInterval(0.2))
        }
        XCTFail("Guided capture did not advance from '\(before)' after tapping \(identifier)", file: file, line: line)
    }

    /// Expects the "x of N" header to show `text`, e.g. "Photo 2 of 8".
    func assertProgress(_ text: String, file: StaticString = #filePath, line: UInt = #line) {
        waitForLabel(element("capture.progress"), contains: text, file: file, line: line)
    }

    /// Guided capture -> "Finish visit" -> review screen with a verification result.
    func finishVisitFromGuidedCapture(file: StaticString = #filePath, line: UInt = #line) {
        let finish = element("capture.finish").exists ? element("capture.finish") : element("capture.allDone.finish")
        waitForEnabled(finish, file: file, line: line)
        finish.tap()
        waitFor(element("review.outcome"), file: file, line: line)
    }
}
