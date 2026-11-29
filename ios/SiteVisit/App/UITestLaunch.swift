import Foundation

/// Deterministic launch mode for the XCUITest suite (`ios/SiteVisitUITests`).
///
/// The UI tests launch the app with `-uitest`. In that mode the app starts from a clean,
/// isolated state on every launch: its own UserDefaults suite, an in-memory API token,
/// a throwaway storage folder, the mock backend, and an unreachable live URL so a
/// developer's locally running backend can never leak into the results.
/// Only compiled into DEBUG builds; Release behaviour is unchanged.
enum UITestLaunch {
    static let argument = "-uitest"
    static let defaultsSuiteName = "sitevisit.uitest"
    /// Port 9 (discard) refuses connections immediately, so "Check server" fails fast and visibly.
    static let unreachableBaseURL = "http://127.0.0.1:9"

    static func isActive(arguments: [String] = ProcessInfo.processInfo.arguments) -> Bool {
        #if DEBUG
        return arguments.contains(argument)
        #else
        return false
        #endif
    }

    /// Builds the container for the current launch: the normal one, or an isolated one under `-uitest`.
    @MainActor
    static func makeContainer(
        arguments: [String] = ProcessInfo.processInfo.arguments,
        environment: [String: String] = ProcessInfo.processInfo.environment
    ) -> AppContainer {
        #if DEBUG
        if isActive(arguments: arguments) {
            return AppContainer(
                config: makeConfig(environment: environment),
                storage: LocalStorageStore(
                    rootURL: storageRoot(wipe: environment["SITEVISIT_UITEST_KEEP_DATA"] != "1")
                )
            )
        }
        #endif
        return AppContainer()
    }

    #if DEBUG
    @MainActor
    static func makeConfig(environment: [String: String]) -> AppConfig {
        let defaults = UserDefaults(suiteName: defaultsSuiteName) ?? .standard
        defaults.removePersistentDomain(forName: defaultsSuiteName)
        // Opt-in live smoke test: point both URLs at a real backend and leave mock mode.
        let liveURL = environment["SITEVISIT_UITEST_LIVE_URL"].flatMap { $0.isEmpty ? nil : $0 }
        defaults.set(liveURL == nil, forKey: "sitevisit.config.useMockBackend")
        defaults.set(liveURL ?? unreachableBaseURL, forKey: "sitevisit.config.backendBaseURL")
        defaults.set(liveURL ?? unreachableBaseURL, forKey: "sitevisit.config.voiceBackendBaseURL")
        defaults.set(false, forKey: "sitevisit.config.useLiveVoiceTranscription")
        defaults.set(false, forKey: "sitevisit.config.speakReplies")
        defaults.set(environment["SITEVISIT_UITEST_OFFLINE"] == "1", forKey: "sitevisit.config.simulateOffline")
        // The test runner passes no SITEVISIT_* env to the app, so the token stays empty unless a test sets one.
        let token = environment["SITEVISIT_UITEST_TOKEN"].flatMap { $0.isEmpty ? nil : $0 }
        return AppConfig(
            userDefaults: defaults,
            tokenStore: InMemoryTokenStore(initialToken: token),
            environment: [:]
        )
    }

    /// Storage folder for UI test launches; wiped unless a test relaunches to check persistence.
    static func storageRoot(wipe: Bool) -> URL {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SiteVisitUITestData", isDirectory: true)
        if wipe {
            try? FileManager.default.removeItem(at: root)
        }
        return root
    }
    #endif
}
