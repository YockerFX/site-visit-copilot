import XCTest
@testable import SiteVisit

@MainActor
final class UITestLaunchTests: XCTestCase {
    func testActiveOnlyWithUITestArgument() {
        XCTAssertTrue(UITestLaunch.isActive(arguments: ["SiteVisit", "-uitest"]))
        XCTAssertFalse(UITestLaunch.isActive(arguments: ["SiteVisit"]))
    }

    func testConfigIsIsolatedMockAndQuiet() {
        let config = UITestLaunch.makeConfig(environment: [:])
        XCTAssertTrue(config.useMockBackend)
        XCTAssertFalse(config.speakReplies)
        XCTAssertFalse(config.useLiveVoiceTranscription)
        XCTAssertFalse(config.simulateOffline)
        XCTAssertFalse(config.hasToken)
        XCTAssertEqual(config.backendBaseURLString, UITestLaunch.unreachableBaseURL)
        XCTAssertEqual(config.voiceBackendBaseURLString, UITestLaunch.unreachableBaseURL)
    }

    func testConfigResetsPreviousRunState() {
        let first = UITestLaunch.makeConfig(environment: [:])
        first.simulateOffline = true
        first.voiceLanguage = .en
        let second = UITestLaunch.makeConfig(environment: [:])
        XCTAssertFalse(second.simulateOffline)
        XCTAssertEqual(second.voiceLanguage, .de)
    }

    func testEnvironmentCanStartOfflineWithToken() {
        let config = UITestLaunch.makeConfig(environment: [
            "SITEVISIT_UITEST_OFFLINE": "1",
            "SITEVISIT_UITEST_TOKEN": "test-token",
        ])
        XCTAssertTrue(config.simulateOffline)
        XCTAssertTrue(config.hasToken)
    }

    func testFreshStorageRootIsEmpty() throws {
        let root = UITestLaunch.freshStorageRoot()
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        try Data("x".utf8).write(to: root.appendingPathComponent("leftover.json"))
        let again = UITestLaunch.freshStorageRoot()
        XCTAssertEqual(root, again)
        XCTAssertFalse(FileManager.default.fileExists(atPath: again.appendingPathComponent("leftover.json").path))
    }
}
