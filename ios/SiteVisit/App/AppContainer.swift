import Foundation
import Observation

@MainActor
@Observable
final class AppContainer {
    let config: AppConfig
    let storage: LocalStorageStore
    let mockService: MockVisitService
    let liveService: LiveBackendServices
    let mockVoiceTranscriptionService: MockVoiceTranscriptionService
    let liveVoiceTranscriptionService: GradiumTranscriptionClient
    let offlineQueue: DefaultOfflineQueueService
    private let apiClient: APIClient
    let visitListViewModel: VisitListViewModel
    let gemmaEngine = GemmaLiteRTVisionEngine()
    let gemmaModelManager = GemmaModelManager()

    private(set) var syncSnapshot: SyncQueueSnapshot = .idle
    private var activeSessions: [String: AuditSessionViewModel] = [:]
    private var cachedChecklists: [String: AuditChecklist] = [:]
    private var cachedVisitsById: [String: VisitSummary] = [:]

    var visitRepository: VisitRepository {
        config.useMockBackend ? mockService : liveService
    }

    var checklistService: ChecklistService {
        config.useMockBackend ? mockService : liveService
    }

    var auditSyncService: AuditSyncService {
        config.useMockBackend ? mockService : liveService
    }

    var voiceTranscriptionService: VoiceTranscriptionService {
        config.shouldUseLiveVoiceTranscription ? liveVoiceTranscriptionService : mockVoiceTranscriptionService
    }

    var activeVisionEngineName: String {
        makeVisionService().engineName
    }

    init(config: AppConfig? = nil, storage: LocalStorageStore = LocalStorageStore()) {
        let resolvedConfig = config ?? AppConfig()
        self.config = resolvedConfig
        self.storage = storage
        self.mockService = MockVisitService(store: storage)

        let unauthorizedNotifier = UnauthorizedNotifier()
        let apiClient = APIClient(
            baseURLProvider: { [resolvedConfig] in
                await MainActor.run { resolvedConfig.resolvedBaseURL }
            },
            tokenProvider: { [resolvedConfig] in
                await MainActor.run { resolvedConfig.currentAPIToken() }
            },
            unauthorizedHandler: { sentToken in
                await unauthorizedNotifier.notify(sentToken: sentToken)
            }
        )
        self.apiClient = apiClient
        let mockVoice = MockVoiceTranscriptionService()
        let liveVoice = GradiumTranscriptionClient(
            unauthorizedHandler: { sentToken in
                await unauthorizedNotifier.notify(sentToken: sentToken)
            },
            connectionProvider: { [resolvedConfig] in
                await MainActor.run { resolvedConfig.voiceConnectionSnapshot() }
            }
        )
        self.mockVoiceTranscriptionService = mockVoice
        self.liveVoiceTranscriptionService = liveVoice

        let transport = LiveUploadJobTransport.makeLiveTransport(
            apiClient: apiClient,
            store: storage,
            transcriptionServiceProvider: { [resolvedConfig] in
                let useLive = await MainActor.run { resolvedConfig.shouldUseLiveVoiceTranscription }
                return useLive ? liveVoice : mockVoice
            },
            voiceLanguageProvider: { [resolvedConfig] in
                await MainActor.run { resolvedConfig.voiceLanguage }
            },
            isMockModeProvider: { [resolvedConfig] in
                await MainActor.run { resolvedConfig.useMockBackend }
            }
        )
        let queue = DefaultOfflineQueueService(
            store: storage,
            startNetworkMonitor: true,
            transport: transport
        )
        self.offlineQueue = queue
        self.liveService = LiveBackendServices(
            client: apiClient,
            store: storage,
            flushBeforeSync: { visitId in
                await queue.flushPendingJobs(forVisitId: visitId)
            }
        )

        // Defer repository capture through weak self so toggling Mock <-> Live works immediately.
        var repoBox: (() -> VisitRepository)?
        self.visitListViewModel = VisitListViewModel(repositoryProvider: {
            repoBox?() ?? MockVisitService()
        })
        repoBox = { [weak self] in
            self?.visitRepository ?? MockVisitService()
        }

        unauthorizedNotifier.setHandler { [weak self] sentToken in
            await self?.handleUnauthorized(sentToken: sentToken)
        }

        Task {
            await applyOfflineSimulation(resolvedConfig.simulateOffline)
            await refreshSyncSnapshot()
        }
    }

    // MARK: - Accounts

    var requiresSignIn: Bool { config.requiresSignIn }

    /// Uploads that would stay on the phone if the user signed out now.
    var pendingUploadCount: Int { PendingUploads.count(in: syncSnapshot) }

    /// Logs in, stores the session token in the Keychain and resumes queued uploads.
    func signIn(username: String, password: String) async throws {
        guard SignInForm.canSubmit(username: username, password: password) else {
            throw SignInError.missingFields
        }
        let response: LoginResponseDTO
        do {
            response = try await apiClient.login(
                username: SignInForm.normalizedUsername(username),
                password: password
            )
        } catch {
            throw SignInError.map(error)
        }
        guard let expiresAt = AuthDateParser.parse(response.expiresAt),
              !response.token.isEmpty else {
            throw SignInError.invalidResponse
        }
        do {
            try config.storeSession(
                token: response.token,
                session: AuthSession(user: response.user, expiresAt: expiresAt)
            )
        } catch {
            throw SignInError.storageFailure
        }
        await offlineQueue.resumeAfterSignIn()
        await refreshSyncSnapshot()
        await visitListViewModel.refresh()
    }

    /// Revokes the session on the server (best effort) and always clears the local token.
    func signOut() async {
        if !config.useMockBackend, config.hasStoredAPIToken {
            try? await apiClient.logout()
        }
        config.endSession(notice: nil)
        if !config.useMockBackend {
            await offlineQueue.markAwaitingSignIn()
        }
        await refreshSyncSnapshot()
    }

    /// Any 401: the session is gone. Queued uploads stay pending.
    func handleUnauthorized(sentToken: String?) async {
        if let sentToken, let current = config.currentAPIToken(), sentToken != current {
            return // answer to a request made before the latest sign-in
        }
        await offlineQueue.markAwaitingSignIn()
        guard !config.useMockBackend, config.hasStoredAPIToken else { return }
        config.endSession(notice: AuthMessages.sessionEnded)
        await refreshSyncSnapshot()
    }

    /// Drops an expired session before the server has to refuse it.
    func validateSession() {
        config.expireSessionIfNeeded()
    }

    func makeVisionService() -> OnDeviceVisionService {
        let preference = config.aiEnginePreference
        return OnDeviceVisionRouter(
            preferenceProvider: { preference },
            gemmaEngine: gemmaEngine
        )
    }

    func makeCameraService() -> CameraService {
        #if targetEnvironment(simulator)
        return MockCameraService()
        #else
        return LiveCameraService()
        #endif
    }

    func makeAudioRecorderService() -> AudioRecorderService {
        #if targetEnvironment(simulator)
        return config.shouldUseLiveVoiceTranscription ? LiveAudioRecorderService() : MockAudioRecorderService()
        #else
        return LiveAudioRecorderService()
        #endif
    }

    func rememberVisit(_ visit: VisitSummary) {
        cachedVisitsById[visit.id] = visit
    }

    func visit(for id: String) -> VisitSummary? {
        cachedVisitsById[id] ?? visitListViewModel.visits.first(where: { $0.id == id })
    }

    func rememberChecklist(_ checklist: AuditChecklist) {
        cachedChecklists[checklist.visitId] = checklist
    }

    func makeObjectDetailViewModel(for visit: VisitSummary) -> ObjectDetailViewModel {
        rememberVisit(visit)
        return ObjectDetailViewModel(
            visit: visit,
            repository: visitRepository,
            checklistService: checklistService
        )
    }

    func auditSession(for visitId: String, initialMode: CaptureMode) -> AuditSessionViewModel {
        if let existing = activeSessions[visitId] {
            existing.switchMode(to: initialMode)
            return existing
        }

        let checklist = cachedChecklists[visitId] ?? fallbackChecklist(for: visitId)
        let session = AuditSessionViewModel(
            visitId: visitId,
            initialMode: initialMode,
            checklist: checklist,
            checklistService: checklistService,
            offlineQueue: offlineQueue,
            cameraService: makeCameraService(),
            audioRecorder: makeAudioRecorderService(),
            visionService: makeVisionService(),
            voiceTranscriptionServiceProvider: { [weak self] in
                self?.voiceTranscriptionService ?? MockVoiceTranscriptionService()
            },
            voiceLanguageProvider: { [weak self] in
                self?.config.voiceLanguage ?? .de
            },
            isOfflineProvider: { [weak self] in
                self?.config.simulateOffline ?? false
            },
            syncService: auditSyncService,
            isMutedProvider: { [weak self] in
                self?.config.isFollowUpSpeechMuted ?? false
            },
            setMutedHandler: { [weak self] muted in
                self?.config.isFollowUpSpeechMuted = muted
            }
        )
        activeSessions[visitId] = session
        return session
    }

    func makeReviewViewModel(for visitId: String) -> AuditReviewViewModel {
        AuditReviewViewModel(
            visitId: visitId,
            syncService: auditSyncService,
            visitRepository: visitRepository,
            isMutedProvider: { [weak self] in
                self?.config.isFollowUpSpeechMuted ?? false
            },
            setMutedHandler: { [weak self] muted in
                self?.config.isFollowUpSpeechMuted = muted
            },
            isRecordingProvider: { [weak self] in
                self?.activeSessions[visitId]?.isRecordingAudio ?? false
            }
        )
    }

    func refreshSyncSnapshot() async {
        syncSnapshot = await offlineQueue.currentSnapshot()
    }

    func retryFailedUploads() async {
        await offlineQueue.retryFailedJobs()
        await refreshSyncSnapshot()
    }

    func applyOfflineSimulation(_ offline: Bool) async {
        await offlineQueue.setSimulatedOffline(offline)
        await mockService.setSimulatedOffline(offline)
        await refreshSyncSnapshot()
    }

    func resetLocalDemoData() async {
        activeSessions.removeAll()
        cachedChecklists.removeAll()
        try? await offlineQueue.clearAllLocalData()
        await mockService.reset()
        await visitListViewModel.refresh()
        await refreshSyncSnapshot()
    }

    private func fallbackChecklist(for visitId: String) -> AuditChecklist {
        let visit = visit(for: visitId)
        return AuditChecklist(
            id: visit?.checklistId ?? "fallback-\(visitId)",
            visitId: visitId,
            jobTypes: visit?.jobTypes ?? [.pv],
            templateName: "Site Visit Checklist",
            fetchedAt: Date(),
            zones: []
        )
    }
}
