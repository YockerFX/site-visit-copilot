import XCTest
@testable import SiteVisit

final class AppTabTests: XCTestCase {
    func testTabOrderAndCount() {
        XCTAssertEqual(AppTab.allCases, [.home, .copilot, .schedule, .settings])
        XCTAssertEqual(AppTab.allCases.count, 4)
    }

    func testTabTitles() {
        XCTAssertEqual(AppTab.home.title, "Home")
        XCTAssertEqual(AppTab.copilot.title, "Voice AI")
        XCTAssertEqual(AppTab.schedule.title, "Schedule")
        XCTAssertEqual(AppTab.settings.title, "Settings")
    }

    func testTabSystemImages() {
        XCTAssertEqual(AppTab.home.systemImage, "house")
        XCTAssertEqual(AppTab.copilot.systemImage, "waveform.circle")
        XCTAssertEqual(AppTab.schedule.systemImage, "calendar")
        XCTAssertEqual(AppTab.settings.systemImage, "gearshape")
    }

    func testTabIdentifiersAreUnique() {
        let ids = Set(AppTab.allCases.map(\.id))
        XCTAssertEqual(ids.count, AppTab.allCases.count)
    }
}
