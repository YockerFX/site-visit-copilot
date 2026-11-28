import Foundation
import Observation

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
        static let isFollowUpSpeechMuted = "sitevisit.config.isFollowUpSpeechMuted"
        static let activeVisitId = "sitevisit.session.activeVisitId"
    }

    static let defaultBaseURLString = "http://localhost:8000"

    private let defaults: UserDefaults
    private let tokenStore: any TokenStoring

    var useMockBackend: Bool {
        didSet { defaults.set(useMockBackend, forKey: Keys.useMockBackend) }
    }

    var backendBaseURLString: String {
        didSet { defaults.set(backendBaseURLString, forKey: Keys.backendBaseURL) }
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
        didSet { defaults.set(aiEnginePreference.rawValue, forKey: Keys.aiEnginePreference) }
    }

    var simulateOffline: Bool {
        didSet { defaults.set(simulateOffline, forKey: Keys.simulateOffline) }
    }

    var isFollowUpSpeechMuted: Bool {
        didSet { defaults.set(isFollowUpSpeechMuted, forKey: Keys.isFollowUpSpeechMuted) }
    }

    var activeVisitId: String? {
        didSet {
            if let activeVisitId {
                defaults.set(activeVisitId, forKey: Keys.activeVisitId)
            } else {
                defaults.removeObject(forKey: Keys.activeVisitId)
            }
        }
    }

    private(set) var hasStoredAPIToken: Bool = false
    private(set) var apiTokenSourceLabel: String = "Not set"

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

        if userDefaults.object(forKey: Keys.useMockBackend) != nil {
            self.useMockBackend = userDefaults.bool(forKey: Keys.useMockBackend)
        } else {
            self.useMockBackend = true
        }

        let resolvedBackendURL = userDefaults.string(forKey: Keys.backendBaseURL) ?? Self.defaultBaseURLString
        self.backendBaseURLString = resolvedBackendURL

        let envVoiceURL = Self.debugEnvironmentValue("SITEVISIT_VOICE_URL", in: environment)
        let envAPIToken = Self.debugEnvironmentValue("SITEVISIT_API_TOKEN", in: environment)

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
            self.useLiveVoiceTranscription = (envVoiceURL != nil || envAPIToken != nil)
        }

        if let rawLang = userDefaults.string(forKey: Keys.voiceLanguage),
           let parsed = VoiceLanguage(rawValue: rawLang) {
            self.voiceLanguage = parsed
        } else {
            self.voiceLanguage = .de
        }

        if let rawEngine = userDefaults.string(forKey: Keys.aiEnginePreference),
           let parsed = OnDeviceAIEnginePreference(rawValue: rawEngine) {
            self.aiEnginePreference = parsed
        } else {
            #if targetEnvironment(simulator)
            self.aiEnginePreference = .mock
            #else
            self.aiEnginePreference = .auto
            #endif
        }

        self.simulateOffline = userDefaults.bool(forKey: Keys.simulateOffline)
        self.isFollowUpSpeechMuted = userDefaults.bool(forKey: Keys.isFollowUpSpeechMuted)
        self.activeVisitId = userDefaults.string(forKey: Keys.activeVisitId)
        refreshAPITokenStatus(environment: environment)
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
