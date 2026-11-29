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
        static let authUser = "sitevisit.auth.user"
        static let authExpiresAt = "sitevisit.auth.expiresAt"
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

    /// Non-secret half of the current login (the token itself lives in the Keychain).
    private(set) var session: AuthSession?
    /// Shown once on the sign-in screen, for example after a 401.
    var sessionNotice: String?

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

    /// A usable credential exists: an unexpired login session, or a manual developer token.
    func hasValidCredential(now: Date = Date()) -> Bool {
        // hasStoredAPIToken mirrors the Keychain (and the debug env token) and is observable.
        guard hasStoredAPIToken else { return false }
        if let session {
            return !session.isExpired(now: now)
        }
        return true
    }

    /// The sign-in screen is shown for the live backend whenever there is no valid credential.
    /// Offline demo (mock) mode talks to no server, so it needs no account.
    var requiresSignIn: Bool {
        !useMockBackend && !hasValidCredential()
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
        self.session = Self.loadSession(from: userDefaults)
        if self.session != nil, tokenStore.readToken() == nil {
            // Keychain was wiped (new device restore, manual clear): the stored login is meaningless.
            Self.removeSessionRecord(from: userDefaults)
            self.session = nil
        }
        refreshAPITokenStatus(environment: environment)
    }

    /// Stores a fresh login: token in the Keychain, user and expiry in UserDefaults.
    func storeSession(token: String, session: AuthSession) throws {
        try tokenStore.saveToken(token)
        let encodedUser = try JSONEncoder().encode(session.user)
        defaults.set(encodedUser, forKey: Keys.authUser)
        defaults.set(session.expiresAt.timeIntervalSince1970, forKey: Keys.authExpiresAt)
        self.session = session
        sessionNotice = nil
        refreshAPITokenStatus()
    }

    /// Signs out locally: drops the Keychain token and the stored login.
    func endSession(notice: String? = nil) {
        try? tokenStore.deleteToken()
        Self.removeSessionRecord(from: defaults)
        session = nil
        sessionNotice = notice
        refreshAPITokenStatus()
    }

    /// Ends the session if its expiry has passed. Returns true when it did.
    @discardableResult
    func expireSessionIfNeeded(now: Date = Date()) -> Bool {
        guard let session, session.isExpired(now: now) else { return false }
        endSession(notice: AuthMessages.sessionEnded)
        return true
    }

    private static func loadSession(from defaults: UserDefaults) -> AuthSession? {
        guard let data = defaults.data(forKey: Keys.authUser),
              let user = try? JSONDecoder().decode(AuthUser.self, from: data),
              defaults.object(forKey: Keys.authExpiresAt) != nil else {
            return nil
        }
        let expires = Date(timeIntervalSince1970: defaults.double(forKey: Keys.authExpiresAt))
        return AuthSession(user: user, expiresAt: expires)
    }

    private static func removeSessionRecord(from defaults: UserDefaults) {
        defaults.removeObject(forKey: Keys.authUser)
        defaults.removeObject(forKey: Keys.authExpiresAt)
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
        // A manually entered developer token replaces any login session.
        Self.removeSessionRecord(from: defaults)
        session = nil
        refreshAPITokenStatus()
    }

    func clearAPIToken() throws {
        try tokenStore.deleteToken()
        Self.removeSessionRecord(from: defaults)
        session = nil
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
            apiTokenSourceLabel = session == nil ? "Saved in Keychain" : "Sign-in session"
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
