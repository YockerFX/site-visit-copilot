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
    let visitListViewModel: VisitListViewModel
    let voiceCopilotViewModel: VisitWorkspaceViewModel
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

        let apiClient = APIClient { [resolvedConfig] in
            await MainActor.run {
                APIClient.ConnectionSnapshot(
                    baseURL: resolvedConfig.resolvedBaseURL,
                    apiToken: resolvedConfig.currentAPIToken()
                )
            }
        }
        self.liveService = LiveBackendServices(client: apiClient, store: storage)
        self.mockVoiceTranscriptionService = MockVoiceTranscriptionService()
        self.liveVoiceTranscriptionService = GradiumTranscriptionClient { [resolvedConfig] in
            await MainActor.run { resolvedConfig.voiceConnectionSnapshot() }
        }
        self.offlineQueue = DefaultOfflineQueueService(store: storage, startNetworkMonitor: true)
        self.voiceCopilotViewModel = VisitWorkspaceViewModel(config: resolvedConfig)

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
