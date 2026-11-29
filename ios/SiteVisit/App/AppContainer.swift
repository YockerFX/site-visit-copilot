import Foundation
import Observation

@MainActor
@Observable
final class AppContainer {
    let config: AppConfig
    let storage: LocalStorageStore
    let apiClient: APIClient
    let mockService: MockVisitService
    let liveService: LiveBackendServices
    let mockVoiceTranscriptionService: MockVoiceTranscriptionService
    let liveVoiceTranscriptionService: GradiumTranscriptionClient
    let offlineQueue: DefaultOfflineQueueService
    let visitListViewModel: VisitListViewModel
    let gemmaEngine = GemmaLiteRTVisionEngine()
    let gemmaModelManager = GemmaModelManager()

    private(set) var syncSnapshot: SyncQueueSnapshot = .idle
    private var activeSessions: [String: AuditSessionViewModel] = [:]
    @ObservationIgnored private var pendingCaptureModes: [String: CaptureMode] = [:]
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

        let client = APIClient { [resolvedConfig] in
            await MainActor.run {
                APIClient.ConnectionSnapshot(
                    baseURL: resolvedConfig.resolvedBaseURL,
                    apiToken: resolvedConfig.currentAPIToken()
                )
            }
        }
        self.apiClient = client
        let live = LiveBackendServices(client: client, store: storage)
        self.liveService = live
        self.mockVoiceTranscriptionService = MockVoiceTranscriptionService()
        self.liveVoiceTranscriptionService = GradiumTranscriptionClient { [resolvedConfig] in
            await MainActor.run { resolvedConfig.voiceConnectionSnapshot() }
        }
        // Wire real HTTP upload transport so queued photos/audio actually sync when back online.
        self.offlineQueue = DefaultOfflineQueueService(
            store: storage,
            startNetworkMonitor: true
        ) { job in
            let (useMock, lang) = await MainActor.run {
                (resolvedConfig.useMockBackend, resolvedConfig.voiceLanguage.rawValue)
            }
            if useMock {
                return true
            }
            return try await live.uploadQueuedJob(job, language: lang)
        }

        // Defer repository capture through weak self so toggling Mock <-> Live works immediately.
        var repoBox: (() -> VisitRepository)?
        self.visitListViewModel = VisitListViewModel(repositoryProvider: {
            repoBox?() ?? MockVisitService()
        })
        repoBox = { [weak self] in
            self?.visitRepository ?? MockVisitService()
        }

        Task {
            await applyOfflineSimulation(resolvedConfig.simulateOffline)
            await refreshSyncSnapshot()
        }
    }

    func makeVisionService() -> OnDeviceVisionService {
        let cfg = config
        return OnDeviceVisionRouter(
            preferenceProvider: { cfg.currentAIEnginePreference },
            gemmaEngine: gemmaEngine
        )
    }

    func makeCameraService() -> CameraService {
        #if targetEnvironment(simulator)
        return MockCameraService()
        #else
        let cam = LiveCameraService()
        cam.setFrameAnalysisEnabled(config.isLocalVisionEnabled)
        return cam
        #endif
    }

    func makeAudioRecorderService() -> AudioRecorderService {
        #if targetEnvironment(simulator)
        return MockAudioRecorderService()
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

    func sessionCounts(for visitId: String) -> (photos: Int, audio: Int) {
        if let session = activeSessions[visitId] {
            return (session.capturedPhotos.count, session.audioNotes.count)
        }
        if let v = visit(for: visitId) {
            return (v.photoCount, v.audioCount)
        }
        return (0, 0)
    }

    func makeObjectDetailViewModel(for visit: VisitSummary) -> ObjectDetailViewModel {
        rememberVisit(visit)
        return ObjectDetailViewModel(
            visit: visit,
            repository: visitRepository,
            checklistService: checklistService,
            syncService: auditSyncService
        )
    }

    /// Called when a capture route is pushed; the next `auditSession(for:)` lookup applies it once.
    func requestCaptureMode(_ mode: CaptureMode, for visitId: String) {
        pendingCaptureModes[visitId] = mode
    }

    func auditSession(for visitId: String, initialMode: CaptureMode) -> AuditSessionViewModel {
        if let existing = activeSessions[visitId] {
            if let fresh = cachedChecklists[visitId] {
                existing.applyRefreshedChecklist(fresh)
            }
            // Only a freshly pushed route may change the mode. This runs inside MainTabView's body, so
            // switching unconditionally re-forced the route mode on every re-render and
            // "Switch to checklist" snapped straight back to the walkthrough.
            if let requested = pendingCaptureModes.removeValue(forKey: visitId) {
                existing.switchMode(to: requested)
            }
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
            auditSyncServiceProvider: { [weak self] in
                self?.auditSyncService
            },
            localVisionEnabledProvider: { [weak self] in
                self?.config.isLocalVisionEnabled ?? false
            },
            voiceTranscriptionServiceProvider: { [weak self] in
                self?.voiceTranscriptionService ?? MockVoiceTranscriptionService()
            },
            voiceLanguageProvider: { [weak self] in
                self?.config.voiceLanguage ?? .de
            },
            isOfflineProvider: { [weak self] in
                self?.config.simulateOffline ?? false
            }
        )
        activeSessions[visitId] = session
        return session
    }

    func makeReviewViewModel(for visitId: String) -> AuditReviewViewModel {
        AuditReviewViewModel(
            visitId: visitId,
            syncService: auditSyncService,
            visitRepository: visitRepository
        )
    }

    func refreshSyncSnapshot() async {
        syncSnapshot = await offlineQueue.currentSnapshot()
    }

    func handleBackendModeChanged() async {
        // Clear cached mock/live sessions so switching modes never leaks stale checklists across stores.
        for session in activeSessions.values {
            session.stopCameraPipeline()
        }
        activeSessions.removeAll()
        cachedChecklists.removeAll()
        cachedVisitsById.removeAll()
        // refresh() keeps the old list on error, which left demo visits on screen after switching to an unreachable live server.
        await visitListViewModel.reloadForNewSource()
        await refreshSyncSnapshot()
    }

    func applyOfflineSimulation(_ offline: Bool) async {
        await offlineQueue.setSimulatedOffline(offline)
        await mockService.setSimulatedOffline(offline)
        await refreshSyncSnapshot()
    }

    func resetLocalDemoData() async {
        for session in activeSessions.values {
            session.stopCameraPipeline()
        }
        activeSessions.removeAll()
        cachedChecklists.removeAll()
        cachedVisitsById.removeAll()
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
