import XCTest

final class HomeUITests: SiteVisitUITestCase {
    func testTodayFeaturedVisitAndLaterRowsRender() {
        waitFor(app.navigationBars["Today"])
        let open = waitFor(button("home.now.open"))
        XCTAssertEqual(open.label, "Continue Visit", "demo-lindenweg is seeded as in progress")
        XCTAssertTrue(app.staticTexts["Lindenweg 7"].exists)
        XCTAssertTrue(app.staticTexts["2 items need review"].exists)
        XCTAssertTrue(element("home.later.demo-sonnenallee").exists)
        XCTAssertTrue(element("home.later.demo-neubauweg").exists)
        attachScreenshot(named: "home")
    }

    func testLaterTodayIsOrderedByTime() {
        let early = waitFor(element("home.later.demo-sonnenallee"))   // 13:00
        let late = waitFor(element("home.later.demo-neubauweg"))      // 15:30
        XCTAssertLessThan(early.frame.minY, late.frame.minY, "13:00 visit must be listed before 15:30")
    }

    func testOpenVisitOpensCurrentVisitAndBackReturns() {
        openCurrentVisit()
        XCTAssertTrue(app.navigationBars["Lindenweg 7"].exists)
        app.navigationBars["Lindenweg 7"].buttons.firstMatch.tap()
        waitFor(element("home.now.open"))
        XCTAssertTrue(app.tabBars.buttons["Today"].isHittable)
    }

    func testEachLaterRowOpensItsVisit() {
        for (id, address) in [("demo-sonnenallee", "Sonnenallee 12"), ("demo-neubauweg", "Neubauweg 4")] {
            tap("home.later.\(id)")
            let nav = waitFor(app.navigationBars[address])
            nav.buttons.firstMatch.tap()
            waitFor(element("home.now.open"))
        }
    }

    func testPullToRefreshKeepsVisits() {
        waitFor(element("home.now.open"))
        let start = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.3))
        let end = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.85))
        start.press(forDuration: 0.1, thenDragTo: end)
        waitFor(element("home.now.open"))
        XCTAssertTrue(element("home.later.demo-sonnenallee").waitForExistence(timeout: timeout))
        XCTAssertFalse(element("home.retry").exists, "Mock refresh must not show a connection issue")
    }
}
