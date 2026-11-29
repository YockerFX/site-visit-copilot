import XCTest

final class ScheduleUITests: SiteVisitUITestCase {
    override func setUpWithError() throws {
        try super.setUpWithError()
        selectTab("Schedule")
        waitFor(app.navigationBars["Schedule"])
    }

    func testTodayListsVisitsInTimeOrderAndOpensOne() {
        let first = waitFor(element("schedule.visit.demo-lindenweg"))
        let mid = waitFor(element("schedule.visit.demo-sonnenallee"))
        let last = waitFor(element("schedule.visit.demo-neubauweg"))
        XCTAssertLessThan(first.frame.minY, mid.frame.minY)
        XCTAssertLessThan(mid.frame.minY, last.frame.minY)
        attachScreenshot(named: "schedule")

        mid.tap()
        let nav = waitFor(app.navigationBars["Sonnenallee 12"])
        nav.buttons.firstMatch.tap()
        waitFor(element("schedule.visit.demo-lindenweg"))
    }

    func testWeekNavigationAndTodayButton() {
        tap("Next week")
        let todayButton = app.navigationBars["Schedule"].buttons["Today"]
        waitFor(todayButton)
        tap("Previous week")
        tap("Previous week")
        waitFor(todayButton)
        todayButton.tap()
        waitForDisappearance(todayButton)
        waitFor(element("schedule.visit.demo-lindenweg"))
    }
}

final class TabBarUITests: SiteVisitUITestCase {
    func testEveryTabReachableAndSelected() {
        let tabs: [(String, XCUIElement)] = [
            ("Schedule", app.navigationBars["Schedule"]),
            ("Settings", app.navigationBars["Settings"]),
            ("Today", app.navigationBars["Today"]),
        ]
        XCTAssertEqual(app.tabBars.buttons.count, 3, "Today, Schedule, Settings")
        for (title, marker) in tabs {
            selectTab(title)
            waitFor(marker)
            XCTAssertTrue(app.tabBars.buttons[title].isSelected, "\(title) tab selected")
            for other in tabs.map(\.0) where other != title {
                XCTAssertFalse(app.tabBars.buttons[other].isSelected, "\(other) not selected while on \(title)")
            }
        }
    }

    func testHomeStackSurvivesTabSwitch() {
        openCurrentVisit()
        selectTab("Schedule")
        selectTab("Today")
        // The pushed visit screen is kept per tab.
        waitFor(element("detail.start"))
    }
}
