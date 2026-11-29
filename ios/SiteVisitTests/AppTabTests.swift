import XCTest
@testable import SiteVisit

final class AppTabTests: XCTestCase {
    func testTabOrderAndCount() {
        XCTAssertEqual(AppTab.allCases, [.home, .schedule, .settings])
        XCTAssertEqual(AppTab.allCases.count, 3)
    }

    func testTabTitles() {
        XCTAssertEqual(AppTab.home.title, "Today")
        XCTAssertEqual(AppTab.schedule.title, "Schedule")
        XCTAssertEqual(AppTab.settings.title, "Settings")
    }

    func testTabSystemImages() {
        XCTAssertEqual(AppTab.home.systemImage, "house")
        XCTAssertEqual(AppTab.schedule.systemImage, "calendar")
        XCTAssertEqual(AppTab.settings.systemImage, "gearshape")
    }

    func testTabIdentifiersAreUnique() {
        let ids = Set(AppTab.allCases.map(\.id))
        XCTAssertEqual(ids.count, AppTab.allCases.count)
    }
}
