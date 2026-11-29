import XCTest

final class HomeUITests: SiteVisitUITestCase {
    func testGreetingNowCardAndLaterRowsRender() {
        waitFor(element("home.greeting"))
        XCTAssertEqual(element("home.greeting").label, "Hello, Uwe")
        XCTAssertTrue(app.staticTexts["3 visits today"].exists)
        XCTAssertEqual(element("home.now.label").label.uppercased(), "NOW")
        XCTAssertTrue(app.staticTexts["Lindenweg 7"].exists)
        XCTAssertTrue(app.staticTexts["Later today"].exists)
        XCTAssertTrue(element("home.later.demo-sonnenallee").exists)
        XCTAssertTrue(element("home.later.demo-neubauweg").exists)
        attachScreenshot(named: "home")
    }

    func testOpenVisitOpensCurrentVisitAndBackReturns() {
        openCurrentVisit()
        XCTAssertEqual(element("detail.address").label, "Lindenweg 7")
        XCTAssertFalse(app.tabBars.firstMatch.isHittable, "Tab bar should be hidden on the visit screen")
        tap("detail.back")
        waitFor(element("home.greeting"))
        XCTAssertTrue(app.tabBars.buttons["Home"].isHittable)
    }

    func testEachLaterRowOpensItsVisit() {
        for (id, address) in [("demo-sonnenallee", "Sonnenallee 12"), ("demo-neubauweg", "Neubauweg 4")] {
            tap("home.later.\(id)")
            waitFor(element("detail.address"))
            XCTAssertEqual(element("detail.address").label, address)
            tap("detail.back")
            waitFor(element("home.greeting"))
        }
    }

    func testPullToRefreshKeepsVisits() {
        waitFor(element("home.now.open"))
        let start = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.25))
        let end = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.85))
        start.press(forDuration: 0.1, thenDragTo: end)
        waitFor(element("home.now.open"))
        XCTAssertTrue(app.staticTexts["3 visits today"].waitForExistence(timeout: timeout))
        XCTAssertTrue(element("home.later.demo-sonnenallee").exists)
    }
}
