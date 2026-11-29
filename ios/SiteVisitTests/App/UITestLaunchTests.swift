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

    func testStorageRootWipesUnlessKeepingData() throws {
        let root = UITestLaunch.storageRoot(wipe: true)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        let leftover = root.appendingPathComponent("leftover.json")
        try Data("x".utf8).write(to: leftover)

        XCTAssertEqual(UITestLaunch.storageRoot(wipe: false), root)
        XCTAssertTrue(FileManager.default.fileExists(atPath: leftover.path))

        XCTAssertEqual(UITestLaunch.storageRoot(wipe: true), root)
        XCTAssertFalse(FileManager.default.fileExists(atPath: leftover.path))
    }

    func testExistingAuditSessionKeepsUserChosenMode() {
        let container = AppContainer(
            config: UITestLaunch.makeConfig(environment: [:]),
            storage: LocalStorageStore(rootURL: FileManager.default.temporaryDirectory
                .appendingPathComponent("AuditSessionModeTest-\(UUID().uuidString)"))
        )
        let first = container.auditSession(for: "demo-lindenweg", initialMode: .auto)
        first.switchMode(to: .manual)
        // Re-rendering the navigation destination asks for the session again with the route's mode.
        let again = container.auditSession(for: "demo-lindenweg", initialMode: .auto)
        XCTAssertTrue(first === again)
        XCTAssertEqual(again.mode, .manual, "Checklist mode chosen by the user must not snap back to the walkthrough")

        // A newly pushed walkthrough route applies its mode exactly once.
        container.requestCaptureMode(.auto, for: "demo-lindenweg")
        XCTAssertEqual(container.auditSession(for: "demo-lindenweg", initialMode: .auto).mode, .auto)
        again.switchMode(to: .manual)
        XCTAssertEqual(container.auditSession(for: "demo-lindenweg", initialMode: .auto).mode, .manual)
    }

    func testLiveURLLeavesMockMode() {
        let config = UITestLaunch.makeConfig(environment: ["SITEVISIT_UITEST_LIVE_URL": "http://192.168.1.10:8000"])
        XCTAssertFalse(config.useMockBackend)
        XCTAssertEqual(config.backendBaseURLString, "http://192.168.1.10:8000")
        XCTAssertEqual(config.voiceBackendBaseURLString, "http://192.168.1.10:8000")
    }
}
