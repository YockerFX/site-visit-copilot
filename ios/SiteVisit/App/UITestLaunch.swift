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
                storage: LocalStorageStore(rootURL: freshStorageRoot())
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
        defaults.set(true, forKey: "sitevisit.config.useMockBackend")
        defaults.set(unreachableBaseURL, forKey: "sitevisit.config.backendBaseURL")
        defaults.set(unreachableBaseURL, forKey: "sitevisit.config.voiceBackendBaseURL")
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

    static func freshStorageRoot() -> URL {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SiteVisitUITestData", isDirectory: true)
        try? FileManager.default.removeItem(at: root)
        return root
    }
    #endif
}
