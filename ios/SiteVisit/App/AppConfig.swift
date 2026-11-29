import Foundation
import Observation
import os

@MainActor
@Observable
final class AppConfig {
    private enum Keys {
        static let useMockBackend = "sitevisit.config.useMockBackend"
        static let backendBaseURL = "sitevisit.config.backendBaseURL"
        static let voiceBackendBaseURL = "sitevisit.config.voiceBackendBaseURL"
        static let useLiveVoiceTranscription = "sitevisit.config.useLiveVoiceTranscription"
        static let voiceLanguage = "sitevisit.config.voiceLanguage"
        static let aiEnginePreference = "sitevisit.config.aiEnginePreference"
        static let simulateOffline = "sitevisit.config.simulateOffline"
        static let speakReplies = "sitevisit.config.speakReplies"
        static let selectedTemplateId = "sitevisit.config.selectedTemplateId"
    }

    // HTTPS only: ATS has no local-networking exception, so plain-http LAN backends are refused.
    static let defaultBaseURLString = "https://svc-backend-4ejqoufb3a-ey.a.run.app"

    private let defaults: UserDefaults
    private let tokenStore: any TokenStoring
    @ObservationIgnored
    private let aiEnginePreferenceLock = OSAllocatedUnfairLock<OnDeviceAIEnginePreference>(initialState: .off)

    nonisolated var currentAIEnginePreference: OnDeviceAIEnginePreference {
        aiEnginePreferenceLock.withLock { $0 }
    }

    var useMockBackend: Bool {
        didSet { defaults.set(useMockBackend, forKey: Keys.useMockBackend) }
    }

    var backendBaseURLString: String {
        didSet {
            defaults.set(backendBaseURLString, forKey: Keys.backendBaseURL)
            // Keep voice URL unified with the single backend server URL unless explicitly customized.
            if voiceBackendBaseURLString != backendBaseURLString {
                voiceBackendBaseURLString = backendBaseURLString
            }
        }
    }

    var voiceBackendBaseURLString: String {
        didSet { defaults.set(voiceBackendBaseURLString, forKey: Keys.voiceBackendBaseURL) }
    }

    var useLiveVoiceTranscription: Bool {
        didSet { defaults.set(useLiveVoiceTranscription, forKey: Keys.useLiveVoiceTranscription) }
    }

    var voiceLanguage: VoiceLanguage {
        didSet { defaults.set(voiceLanguage.rawValue, forKey: Keys.voiceLanguage) }
    }

    var aiEnginePreference: OnDeviceAIEnginePreference {
        didSet {
            defaults.set(aiEnginePreference.rawValue, forKey: Keys.aiEnginePreference)
            let updated = aiEnginePreference
            aiEnginePreferenceLock.withLock { $0 = updated }
        }
    }

    var isLocalVisionEnabled: Bool {
        get { aiEnginePreference != .off }
        set {
            if newValue {
                if aiEnginePreference == .off {
                    #if targetEnvironment(simulator)
                    aiEnginePreference = .mock
                    #else
                    aiEnginePreference = GemmaRuntimeGuard.canActivateGemma ? .auto : .appleVisionOCR
                    #endif
                }
            } else {
                aiEnginePreference = .off
            }
        }
    }

    var simulateOffline: Bool {
        didSet { defaults.set(simulateOffline, forKey: Keys.simulateOffline) }
    }

    var speakReplies: Bool {
        didSet { defaults.set(speakReplies, forKey: Keys.speakReplies) }
    }

    var selectedTemplateId: String {
        didSet { defaults.set(selectedTemplateId, forKey: Keys.selectedTemplateId) }
    }

    private(set) var hasStoredAPIToken: Bool = false
    private(set) var apiTokenSourceLabel: String = "Not set"

    /// Bumped on every token save/clear. The token store (Keychain) is not observable, so views
    /// reading `hasToken` (Voice AI setup banner, talk button) would otherwise never refresh.
    private(set) var tokenRevision = 0

    var hasToken: Bool {
        _ = tokenRevision
        return currentAPIToken()?.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty == false
    }

    var language: String {
        voiceLanguage.rawValue
    }

    var effectiveVoiceBackendURL: String {
        let trimmedVoice = voiceBackendBaseURLString.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmedVoice.isEmpty ? backendBaseURLString : trimmedVoice
    }

    var isDevBuild: Bool {
        #if DEV_BUILD
        return true
        #else
        return false
        #endif
    }

    var shouldUseLiveVoiceTranscription: Bool {
        useLiveVoiceTranscription || !useMockBackend
    }

    var resolvedBaseURL: URL {
        let trimmed = backendBaseURLString.trimmingCharacters(in: .whitespacesAndNewlines)
        if let url = URL(string: trimmed), url.scheme != nil {
            return url
        }
        return URL(string: Self.defaultBaseURLString)!
    }

    init(
        userDefaults: UserDefaults = .standard,
        tokenStore: any TokenStoring = KeychainTokenStore(),
        environment: [String: String] = ProcessInfo.processInfo.environment
    ) {
        self.defaults = userDefaults
        self.tokenStore = tokenStore

        let envLiveBackend = Self.debugEnvironmentValue("SITEVISIT_LIVE_BACKEND", in: environment)
        let envBackendURL = Self.debugEnvironmentValue("SITEVISIT_BACKEND_URL", in: environment)
        let envVoiceURL = Self.debugEnvironmentValue("SITEVISIT_VOICE_URL", in: environment)
        let envAPIToken = Self.debugEnvironmentValue("SITEVISIT_API_TOKEN", in: environment)

        if envLiveBackend == "1" {
            self.useMockBackend = false
        } else if envLiveBackend == "0" {
            self.useMockBackend = true
        } else if userDefaults.object(forKey: Keys.useMockBackend) != nil {
            self.useMockBackend = userDefaults.bool(forKey: Keys.useMockBackend)
        } else {
            self.useMockBackend = true
        }

        let resolvedBackendURL = envBackendURL
            ?? userDefaults.string(forKey: Keys.backendBaseURL)
            ?? Self.defaultBaseURLString
        self.backendBaseURLString = resolvedBackendURL

        if let storedVoiceURL = userDefaults.string(forKey: Keys.voiceBackendBaseURL), !storedVoiceURL.isEmpty {
            self.voiceBackendBaseURLString = storedVoiceURL
        } else if let envVoiceURL {
            self.voiceBackendBaseURLString = envVoiceURL
        } else {
            self.voiceBackendBaseURLString = resolvedBackendURL
        }

        if userDefaults.object(forKey: Keys.useLiveVoiceTranscription) != nil {
            self.useLiveVoiceTranscription = userDefaults.bool(forKey: Keys.useLiveVoiceTranscription)
        } else {
            self.useLiveVoiceTranscription = (envVoiceURL != nil || envAPIToken != nil || envLiveBackend == "1")
        }

        if let rawLang = userDefaults.string(forKey: Keys.voiceLanguage),
           let parsed = VoiceLanguage(rawValue: rawLang) {
            self.voiceLanguage = parsed
        } else {
            self.voiceLanguage = .de
        }

        let resolvedEngine: OnDeviceAIEnginePreference
        if let rawEngine = userDefaults.string(forKey: Keys.aiEnginePreference),
           let parsed = OnDeviceAIEnginePreference(rawValue: rawEngine) {
            resolvedEngine = parsed
        } else if GemmaRuntimeGuard.canActivateGemma {
            resolvedEngine = .auto
        } else {
            // Backend Gemini Vision is primary; on-device local vision is strictly opt-in unless Gemma is installed.
            resolvedEngine = .off
        }
        self.aiEnginePreference = resolvedEngine

        self.simulateOffline = userDefaults.bool(forKey: Keys.simulateOffline)
        if userDefaults.object(forKey: Keys.speakReplies) == nil {
            self.speakReplies = true
        } else {
            self.speakReplies = userDefaults.bool(forKey: Keys.speakReplies)
        }
        self.selectedTemplateId = userDefaults.string(forKey: Keys.selectedTemplateId) ?? "default"
        self.aiEnginePreferenceLock.withLock { $0 = resolvedEngine }
        refreshAPITokenStatus(environment: environment)
    }

    func makeCopilotAPIClient(
        environment: [String: String] = ProcessInfo.processInfo.environment
    ) throws -> SiteVisitAPI {
        let base = try Self.resolveBaseURL(effectiveVoiceBackendURL)
        let token = (currentAPIToken(environment: environment) ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        return SiteVisitAPI(baseURL: base, apiToken: token)
    }

    nonisolated static func resolveBaseURL(_ raw: String) throws -> URL {
        var trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        while trimmed.hasSuffix("/") {
            trimmed.removeLast()
        }
        guard !trimmed.isEmpty,
              let components = URLComponents(string: trimmed),
              let scheme = components.scheme?.lowercased(),
              scheme == "http" || scheme == "https",
              components.host?.isEmpty == false,
              let url = components.url
        else {
            throw APIError.invalidConfiguration("Invalid backend URL: \(raw)")
        }
        return url
    }

    nonisolated static func resolveWebSocketURL(base: URL, path: String) throws -> URL {
        guard var components = URLComponents(url: base, resolvingAgainstBaseURL: false) else {
            throw APIError.invalidConfiguration("Could not construct WebSocket URL.")
        }
        switch components.scheme?.lowercased() {
        case "https":
            components.scheme = "wss"
        case "http":
            components.scheme = "ws"
        default:
            throw APIError.invalidConfiguration("Unsupported scheme for WebSocket.")
        }
        let normalizedPath = path.hasPrefix("/") ? path : "/\(path)"
        components.path = (components.path == "/" ? "" : components.path) + normalizedPath
        guard let url = components.url else {
            throw APIError.invalidConfiguration("Invalid WebSocket URL.")
        }
        return url
    }

    func currentAPIToken(environment: [String: String] = ProcessInfo.processInfo.environment) -> String? {
        tokenStore.resolvedToken(environment: environment)
    }

    func saveAPIToken(_ rawToken: String) throws {
        let trimmed = rawToken.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty {
            try tokenStore.deleteToken()
        } else {
            try tokenStore.saveToken(trimmed)
        }
        refreshAPITokenStatus()
    }

    func clearAPIToken() throws {
        try tokenStore.deleteToken()
        refreshAPITokenStatus()
    }

    func voiceConnectionSnapshot(
        environment: [String: String] = ProcessInfo.processInfo.environment
    ) -> VoiceConnectionSnapshot {
        let trimmedVoiceURL = voiceBackendBaseURLString.trimmingCharacters(in: .whitespacesAndNewlines)
        let effectiveURL = trimmedVoiceURL.isEmpty ? backendBaseURLString : trimmedVoiceURL
        return VoiceConnectionSnapshot(
            baseURL: effectiveURL,
            apiToken: currentAPIToken(environment: environment)
        )
    }

    func refreshAPITokenStatus(environment: [String: String] = ProcessInfo.processInfo.environment) {
        tokenRevision += 1
        if let saved = tokenStore.readToken()?.trimmingCharacters(in: .whitespacesAndNewlines), !saved.isEmpty {
            hasStoredAPIToken = true
            apiTokenSourceLabel = "Saved in Keychain"
        } else if Self.debugEnvironmentValue("SITEVISIT_API_TOKEN", in: environment) != nil {
            hasStoredAPIToken = true
            apiTokenSourceLabel = "Debug launch env"
        } else {
            hasStoredAPIToken = false
            apiTokenSourceLabel = "Not set"
        }
    }

    private static func debugEnvironmentValue(_ key: String, in environment: [String: String]) -> String? {
        #if DEBUG
        guard let raw = environment[key]?.trimmingCharacters(in: .whitespacesAndNewlines), !raw.isEmpty else {
            return nil
        }
        return raw
        #else
        return nil
        #endif
    }
}
