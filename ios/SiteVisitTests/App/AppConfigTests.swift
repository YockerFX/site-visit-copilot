import Observation
import XCTest
@testable import SiteVisit

@MainActor
final class AppConfigTests: XCTestCase {
    func testAppConfigPersistsSettingsInIsolatedUserDefaults() {
        let suiteName = "com.reonic.sitevisit.tests.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suiteName)!
        defer { defaults.removePersistentDomain(forName: suiteName) }

        let config1 = AppConfig(userDefaults: defaults)
        XCTAssertTrue(config1.useMockBackend)
        XCTAssertEqual(config1.backendBaseURLString, AppConfig.defaultBaseURLString)

        config1.useMockBackend = false
        config1.backendBaseURLString = "http://192.168.1.42:8000"
        config1.aiEnginePreference = .gemmaLiteRT
        config1.simulateOffline = true

        let config2 = AppConfig(userDefaults: defaults)
        XCTAssertFalse(config2.useMockBackend)
        XCTAssertEqual(config2.backendBaseURLString, "http://192.168.1.42:8000")
        XCTAssertEqual(config2.resolvedBaseURL.absoluteString, "http://192.168.1.42:8000")
        XCTAssertEqual(config2.aiEnginePreference, .gemmaLiteRT)
        XCTAssertTrue(config2.simulateOffline)
    }

    func testHasTokenNotifiesObserversOnSaveAndClear() throws {
        let suiteName = "com.reonic.sitevisit.tests.token.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suiteName)!
        defer { defaults.removePersistentDomain(forName: suiteName) }
        let config = AppConfig(userDefaults: defaults, tokenStore: InMemoryTokenStore(), environment: [:])

        var changed = false
        withObservationTracking { _ = config.hasToken } onChange: { changed = true }
        try config.saveAPIToken("abc")
        XCTAssertTrue(changed, "Saving a token must invalidate views that read hasToken")
        XCTAssertTrue(config.hasToken)

        changed = false
        withObservationTracking { _ = config.hasToken } onChange: { changed = true }
        try config.clearAPIToken()
        XCTAssertTrue(changed, "Clearing a token must invalidate views that read hasToken")
        XCTAssertFalse(config.hasToken)
    }

    func testVoiceSettingsAndTokenStorePersistence() throws {
        let suiteName = "com.reonic.sitevisit.tests.voice.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suiteName)!
        defer { defaults.removePersistentDomain(forName: suiteName) }

        let tokenStore = InMemoryTokenStore()
        let config1 = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        XCTAssertEqual(config1.voiceBackendBaseURLString, AppConfig.defaultBaseURLString)
        XCTAssertEqual(config1.voiceLanguage, .de)
        XCTAssertFalse(config1.useLiveVoiceTranscription)
        XCTAssertFalse(config1.hasStoredAPIToken)
        XCTAssertNil(config1.currentAPIToken(environment: [:]))

        config1.voiceBackendBaseURLString = "http://10.6.67.39:8000"
        config1.voiceLanguage = .en
        config1.useLiveVoiceTranscription = true
        try config1.saveAPIToken("secret-gradium-token")

        XCTAssertTrue(config1.hasStoredAPIToken)
        XCTAssertEqual(config1.apiTokenSourceLabel, "Saved in Keychain")
        XCTAssertEqual(config1.voiceConnectionSnapshot(environment: [:]), VoiceConnectionSnapshot(
            baseURL: "http://10.6.67.39:8000",
            apiToken: "secret-gradium-token"
        ))

        let config2 = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        XCTAssertEqual(config2.voiceBackendBaseURLString, "http://10.6.67.39:8000")
        XCTAssertEqual(config2.voiceLanguage, .en)
        XCTAssertTrue(config2.useLiveVoiceTranscription)
        XCTAssertEqual(config2.currentAPIToken(environment: [:]), "secret-gradium-token")

        try config2.clearAPIToken()
        XCTAssertFalse(config2.hasStoredAPIToken)
        XCTAssertNil(config2.currentAPIToken(environment: [:]))
    }

    func testDebugEnvironmentPrefillsVoiceURLAndAPIToken() {
        let suiteName = "com.reonic.sitevisit.tests.voiceenv.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suiteName)!
        defer { defaults.removePersistentDomain(forName: suiteName) }

        let tokenStore = InMemoryTokenStore()
        let env = [
            "SITEVISIT_VOICE_URL": "http://127.0.0.1:8000",
            "SITEVISIT_API_TOKEN": "env-dev-token",
        ]
        let config = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: env)

        XCTAssertTrue(config.useLiveVoiceTranscription)
        XCTAssertEqual(config.voiceBackendBaseURLString, "http://127.0.0.1:8000")
        XCTAssertTrue(config.hasStoredAPIToken)
        XCTAssertEqual(config.apiTokenSourceLabel, "Debug launch env")
        XCTAssertEqual(config.currentAPIToken(environment: env), "env-dev-token")
    }
}
