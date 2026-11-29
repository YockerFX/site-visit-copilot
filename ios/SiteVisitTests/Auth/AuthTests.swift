import XCTest
@testable import SiteVisit

final class SignInErrorMappingTests: XCTestCase {
    func testWrongCredentialsMessageFor401() {
        let error = SignInError.map(APIClientError.httpStatus(401, #"{"detail":"Invalid username or password"}"#))
        XCTAssertEqual(error, .wrongCredentials)
        XCTAssertEqual(error.message, "Sign-in failed. Username or password did not match. Try again.")
    }

    func testTooManyAttemptsMessageFor429() {
        let error = SignInError.map(APIClientError.httpStatus(429, ""))
        XCTAssertEqual(error, .tooManyAttempts)
        XCTAssertEqual(error.message, "Too many tries. Wait a minute, then try again.")
    }

    func testNetworkFailuresMapToUnreachableMessage() {
        let expected = "Can't reach the office. Check your connection and try again."
        for code in [URLError.Code.notConnectedToInternet, .cannotConnectToHost, .timedOut, .cannotFindHost] {
            let error = SignInError.map(URLError(code))
            XCTAssertEqual(error, .unreachable)
            XCTAssertEqual(error.message, expected)
        }
    }

    func testServerAndDecodingFailuresAreNotReportedAsWrongPassword() {
        XCTAssertEqual(SignInError.map(APIClientError.httpStatus(500, "")), .server(500))
        XCTAssertTrue(SignInError.server(503).message.contains("office"))
        XCTAssertEqual(SignInError.map(APIClientError.invalidResponse), .invalidResponse)
        let decoding = DecodingError.dataCorrupted(.init(codingPath: [], debugDescription: "bad"))
        XCTAssertEqual(SignInError.map(decoding), .invalidResponse)
    }

    func testExistingSignInErrorPassesThrough() {
        XCTAssertEqual(SignInError.map(SignInError.storageFailure), .storageFailure)
    }
}

final class SignInFormTests: XCTestCase {
    func testUsernameIsTrimmedAndLowercased() {
        XCTAssertEqual(SignInForm.normalizedUsername("  Uwe.Meier \n"), "uwe.meier")
    }

    func testSubmitNeedsBothFieldsAndKeepsPasswordSpaces() {
        XCTAssertFalse(SignInForm.canSubmit(username: "", password: "password1"))
        XCTAssertFalse(SignInForm.canSubmit(username: "   ", password: "password1"))
        XCTAssertFalse(SignInForm.canSubmit(username: "uwe", password: ""))
        XCTAssertTrue(SignInForm.canSubmit(username: "Uwe", password: " "))
        XCTAssertTrue(SignInForm.canSubmit(username: "uwe", password: "password1"))
    }
}

final class AuthSessionTests: XCTestCase {
    private let user = AuthUser(username: "uwe", displayName: "Uwe Meier", role: "consultant")

    func testSessionExpiryCheckIncludesLeeway() {
        let expires = Date(timeIntervalSince1970: 1_000_000)
        let session = AuthSession(user: user, expiresAt: expires)
        XCTAssertFalse(session.isExpired(now: expires.addingTimeInterval(-3600)))
        XCTAssertFalse(session.isExpired(now: expires.addingTimeInterval(-31)))
        XCTAssertTrue(session.isExpired(now: expires.addingTimeInterval(-29)))
        XCTAssertTrue(session.isExpired(now: expires))
        XCTAssertTrue(session.isExpired(now: expires.addingTimeInterval(60)))
    }

    func testShownNameFallsBackToUsername() {
        XCTAssertEqual(user.shownName, "Uwe Meier")
        XCTAssertEqual(AuthUser(username: "uwe", displayName: "  ", role: "planner").shownName, "uwe")
    }

    func testLoginResponseDecodesContractShape() throws {
        let json = """
        {"token":"abc","expires_at":"2026-11-29T20:00:00+00:00",
         "user":{"username":"lisa","display_name":"Lisa Meier","role":"planner"}}
        """
        let dto = try JSONDecoder().decode(LoginResponseDTO.self, from: Data(json.utf8))
        XCTAssertEqual(dto.token, "abc")
        XCTAssertEqual(dto.user, AuthUser(username: "lisa", displayName: "Lisa Meier", role: "planner"))
        XCTAssertNotNil(AuthDateParser.parse(dto.expiresAt))
    }

    func testDateParserAcceptsServerVariants() throws {
        let expected = Date(timeIntervalSince1970: 1_796_000_000)
        let base = ISO8601DateFormatter()
        base.formatOptions = [.withInternetDateTime]
        let zulu = base.string(from: expected)
        XCTAssertEqual(try XCTUnwrap(AuthDateParser.parse(zulu)).timeIntervalSince1970, expected.timeIntervalSince1970, accuracy: 0.001)

        let naive = String(zulu.dropLast())
        XCTAssertEqual(try XCTUnwrap(AuthDateParser.parse(naive)).timeIntervalSince1970, expected.timeIntervalSince1970, accuracy: 0.001)

        let offset = String(zulu.dropLast()) + "+00:00"
        XCTAssertEqual(try XCTUnwrap(AuthDateParser.parse(offset)).timeIntervalSince1970, expected.timeIntervalSince1970, accuracy: 0.001)

        let micro = String(zulu.dropLast()) + ".250000+00:00"
        XCTAssertEqual(try XCTUnwrap(AuthDateParser.parse(micro)).timeIntervalSince1970, expected.timeIntervalSince1970 + 0.25, accuracy: 0.001)

        let microNaive = String(zulu.dropLast()) + ".250000"
        XCTAssertEqual(try XCTUnwrap(AuthDateParser.parse(microNaive)).timeIntervalSince1970, expected.timeIntervalSince1970 + 0.25, accuracy: 0.001)

        XCTAssertNil(AuthDateParser.parse("not a date"))
    }

    func testPendingUploadWarningWording() {
        XCTAssertTrue(PendingUploads.signOutWarning(count: 1).hasPrefix("1 photo or note is not sent yet."))
        XCTAssertTrue(PendingUploads.signOutWarning(count: 4).hasPrefix("4 photos and notes are not sent yet."))
        let snapshot = SyncQueueSnapshot(
            isOnline: true,
            pendingCount: 2,
            syncingCount: 1,
            failedCount: 3,
            lastSyncedAt: nil,
            lastFailureReason: nil
        )
        XCTAssertEqual(PendingUploads.count(in: snapshot), 6)
    }
}

final class UnauthorizedClassificationTests: XCTestCase {
    func testHTTP401WaitsForSignInInsteadOfFailing() {
        XCTAssertEqual(LiveUploadJobTransport.classifyHTTPStatus(401, body: ""), .awaitingSignIn)
    }

    func testOtherStatusesKeepTheirClassification() {
        XCTAssertEqual(LiveUploadJobTransport.classifyHTTPStatus(202, body: ""), .acknowledged)
        XCTAssertEqual(
            LiveUploadJobTransport.classifyHTTPStatus(403, body: ""),
            .permanentFailure(reason: LiveUploadJobTransport.authFailureMessage)
        )
        XCTAssertEqual(
            LiveUploadJobTransport.classifyHTTPStatus(429, body: ""),
            .retryableFailure(reason: "Office is busy. Will try again")
        )
        XCTAssertEqual(
            LiveUploadJobTransport.classifyHTTPStatus(500, body: ""),
            .retryableFailure(reason: "Office had a problem. Will try again")
        )
    }

    func testVoiceUnauthorizedWaitsForSignIn() {
        XCTAssertEqual(LiveUploadJobTransport.classifyVoiceError(.unauthorized), .awaitingSignIn)
        XCTAssertEqual(LiveUploadJobTransport.classifyVoiceError(.missingAPIToken), .awaitingSignIn)
        XCTAssertEqual(
            LiveUploadJobTransport.classifyVoiceError(.badRequest("x")),
            .permanentFailure(reason: "x")
        )
    }

    func testBearerTokenIsReadBackFromRequest() {
        var request = URLRequest(url: URL(string: "http://127.0.0.1:8000/api/visits")!)
        XCTAssertNil(APIClient.bearerToken(in: request))
        request.setValue("Bearer session-token", forHTTPHeaderField: "Authorization")
        XCTAssertEqual(APIClient.bearerToken(in: request), "session-token")
    }
}

@MainActor
final class SessionStorageTests: XCTestCase {
    private func freshDefaults() -> UserDefaults {
        let suiteName = "com.reonic.sitevisit.tests.auth.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suiteName)!
        addTeardownBlock { defaults.removePersistentDomain(forName: suiteName) }
        return defaults
    }

    private func makeSession(expiringIn seconds: TimeInterval, now: Date = Date()) -> AuthSession {
        AuthSession(
            user: AuthUser(username: "uwe", displayName: "Uwe Meier", role: "consultant"),
            expiresAt: now.addingTimeInterval(seconds)
        )
    }

    func testStoreSessionPutsTokenInKeychainStoreAndUserInDefaults() throws {
        let defaults = freshDefaults()
        let tokenStore = InMemoryTokenStore()
        let config = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        config.useMockBackend = false
        XCTAssertTrue(config.requiresSignIn)

        try config.storeSession(token: "session-token", session: makeSession(expiringIn: 3600))

        XCTAssertEqual(tokenStore.readToken(), "session-token")
        XCTAssertEqual(config.currentAPIToken(environment: [:]), "session-token")
        XCTAssertEqual(config.session?.user.shownName, "Uwe Meier")
        XCTAssertFalse(config.requiresSignIn)
        XCTAssertEqual(config.apiTokenSourceLabel, "Sign-in session")

        // The token must not leak into UserDefaults.
        for (_, value) in defaults.dictionaryRepresentation() {
            XCTAssertNotEqual(value as? String, "session-token")
        }

        let reloaded = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        XCTAssertEqual(reloaded.session?.user.username, "uwe")
        XCTAssertEqual(reloaded.session?.expiresAt.timeIntervalSince1970 ?? 0,
                       config.session?.expiresAt.timeIntervalSince1970 ?? -1,
                       accuracy: 0.001)
    }

    func testSignOutClearsTokenAndSession() throws {
        let defaults = freshDefaults()
        let tokenStore = InMemoryTokenStore()
        let config = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        config.useMockBackend = false
        try config.storeSession(token: "session-token", session: makeSession(expiringIn: 3600))

        config.endSession()

        XCTAssertNil(tokenStore.readToken())
        XCTAssertNil(config.session)
        XCTAssertNil(config.sessionNotice)
        XCTAssertFalse(config.hasStoredAPIToken)
        XCTAssertTrue(config.requiresSignIn)

        let reloaded = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        XCTAssertNil(reloaded.session)
    }

    func testExpiredSessionIsEndedWithNotice() throws {
        let defaults = freshDefaults()
        let tokenStore = InMemoryTokenStore()
        let config = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        config.useMockBackend = false
        let now = Date()
        try config.storeSession(token: "session-token", session: makeSession(expiringIn: 3600, now: now))

        XCTAssertFalse(config.expireSessionIfNeeded(now: now.addingTimeInterval(60)))
        XCTAssertNotNil(tokenStore.readToken())

        XCTAssertTrue(config.expireSessionIfNeeded(now: now.addingTimeInterval(3601)))
        XCTAssertNil(tokenStore.readToken())
        XCTAssertEqual(config.sessionNotice, "Your session has ended. Please sign in again.")
        XCTAssertTrue(config.requiresSignIn)
    }

    func testExpiredSessionCountsAsNoCredentialEvenBeforeCleanup() throws {
        let defaults = freshDefaults()
        let config = AppConfig(userDefaults: defaults, tokenStore: InMemoryTokenStore(), environment: [:])
        config.useMockBackend = false
        let now = Date()
        try config.storeSession(token: "session-token", session: makeSession(expiringIn: 100, now: now))
        XCTAssertTrue(config.hasValidCredential(now: now))
        XCTAssertFalse(config.hasValidCredential(now: now.addingTimeInterval(200)))
    }

    func testSuccessfulStoreClearsEarlierNotice() throws {
        let defaults = freshDefaults()
        let config = AppConfig(userDefaults: defaults, tokenStore: InMemoryTokenStore(), environment: [:])
        config.endSession(notice: AuthMessages.sessionEnded)
        XCTAssertEqual(config.sessionNotice, AuthMessages.sessionEnded)
        try config.storeSession(token: "t", session: makeSession(expiringIn: 3600))
        XCTAssertNil(config.sessionNotice)
    }

    func testManualDeveloperTokenCountsAsCredentialAndReplacesSession() throws {
        let defaults = freshDefaults()
        let tokenStore = InMemoryTokenStore()
        let config = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        config.useMockBackend = false
        try config.saveAPIToken("dev-api-token")
        XCTAssertFalse(config.requiresSignIn)
        XCTAssertNil(config.session)
        XCTAssertEqual(config.apiTokenSourceLabel, "Saved in Keychain")

        try config.storeSession(token: "session-token", session: makeSession(expiringIn: 3600))
        try config.saveAPIToken("dev-api-token")
        XCTAssertNil(config.session)
        XCTAssertEqual(tokenStore.readToken(), "dev-api-token")
    }

    func testOfflineDemoModeNeverRequiresSignIn() {
        let defaults = freshDefaults()
        let config = AppConfig(userDefaults: defaults, tokenStore: InMemoryTokenStore(), environment: [:])
        XCTAssertTrue(config.useMockBackend)
        XCTAssertFalse(config.requiresSignIn)
    }

    func testStoredSessionIsDroppedWhenKeychainTokenIsGone() throws {
        let defaults = freshDefaults()
        let config = AppConfig(userDefaults: defaults, tokenStore: InMemoryTokenStore(), environment: [:])
        try config.storeSession(token: "session-token", session: makeSession(expiringIn: 3600))
        let reloaded = AppConfig(userDefaults: defaults, tokenStore: InMemoryTokenStore(), environment: [:])
        XCTAssertNil(reloaded.session)
    }

    func testContainerSignOutClearsKeychainToken() async throws {
        let defaults = freshDefaults()
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-auth-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }
        let tokenStore = InMemoryTokenStore()
        let config = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        config.useMockBackend = false
        // Nothing listens on port 1, so the best-effort logout request fails fast and is ignored.
        config.backendBaseURLString = "http://127.0.0.1:1"
        try config.storeSession(token: "session-token", session: makeSession(expiringIn: 3600))
        let container = AppContainer(config: config, storage: LocalStorageStore(rootURL: tempRoot))

        await container.signOut()

        XCTAssertNil(tokenStore.readToken())
        XCTAssertNil(config.session)
        let waiting = await container.offlineQueue.isWaitingForSignIn
        XCTAssertTrue(waiting)
    }

    func testContainerSignOutInDemoModeKeepsUploadsRunning() async throws {
        let defaults = freshDefaults()
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-auth-demo-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }
        let tokenStore = InMemoryTokenStore()
        let config = AppConfig(userDefaults: defaults, tokenStore: tokenStore, environment: [:])
        XCTAssertTrue(config.useMockBackend)
        try config.storeSession(token: "session-token", session: makeSession(expiringIn: 3600))
        let container = AppContainer(config: config, storage: LocalStorageStore(rootURL: tempRoot))

        await container.signOut()

        XCTAssertNil(tokenStore.readToken())
        let waiting = await container.offlineQueue.isWaitingForSignIn
        XCTAssertFalse(waiting)
    }
}
