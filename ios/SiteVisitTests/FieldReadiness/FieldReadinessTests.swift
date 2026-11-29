import AVFoundation
import UIKit
import XCTest
@testable import SiteVisit

private final class FakeURLProtocol: URLProtocol {
    nonisolated(unsafe) static var handler: ((URLRequest) throws -> (HTTPURLResponse, Data))?
    private static let lock = NSLock()
    nonisolated(unsafe) private static var _recordedRequests: [URLRequest] = []
    nonisolated(unsafe) private static var _recordedBodies: [Data] = []

    static var recordedRequests: [URLRequest] {
        lock.withLock { _recordedRequests }
    }

    static var recordedBodies: [Data] {
        lock.withLock { _recordedBodies }
    }

    static func reset() {
        lock.withLock {
            _recordedRequests.removeAll()
            _recordedBodies.removeAll()
        }
        handler = nil
    }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        let body = Self.extractBody(from: request)
        Self.lock.withLock {
            Self._recordedRequests.append(request)
            Self._recordedBodies.append(body)
        }

        guard let handler = Self.handler else {
            client?.urlProtocol(self, didFailWithError: URLError(.badServerResponse))
            return
        }

        do {
            let (response, data) = try handler(request)
            client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: data)
            client?.urlProtocolDidFinishLoading(self)
        } catch {
            client?.urlProtocol(self, didFailWithError: error)
        }
    }

    override func stopLoading() {}

    private static func extractBody(from request: URLRequest) -> Data {
        if let body = request.httpBody {
            return body
        }
        guard let stream = request.httpBodyStream else { return Data() }
        stream.open()
        defer { stream.close() }
        var data = Data()
        var buffer = [UInt8](repeating: 0, count: 4096)
        while stream.hasBytesAvailable {
            let count = stream.read(&buffer, maxLength: buffer.count)
            if count > 0 {
                data.append(buffer, count: count)
            } else {
                break
            }
        }
        return data
    }
}

private final class StubVisionEngine: OnDeviceVisionService, @unchecked Sendable {
    let engineName: String
    let isReady: Bool

    init(engineName: String, isReady: Bool) {
        self.engineName = engineName
        self.isReady = isReady
    }

    func prepare() async throws {}

    func analyze(jpegData: Data, activeChecklist: AuditChecklist) async throws -> VisionRecognitionResult {
        .empty(engineName: engineName)
    }
}

@MainActor
private final class FakeSpeechSynthesizer: SpeechSynthesizing {
    private(set) var spokenUtterances: [(text: String, language: String)] = []
    private(set) var stopCount = 0
    private(set) var isSpeaking = false

    func speak(_ text: String, language: String) {
        spokenUtterances.append((text: text, language: language))
        isSpeaking = true
    }

    func stopSpeaking() {
        stopCount += 1
        isSpeaking = false
    }
}

private actor StubAuditSyncService: AuditSyncService {
    let result: VerificationResult

    init(result: VerificationResult) {
        self.result = result
    }

    func submitAudit(
        visitId: String,
        checklist: AuditChecklist,
        photos: [CapturedPhoto],
        audioNotes: [AudioNote],
        draftFacts: [OnDeviceDraftFact]
    ) async throws -> VerificationResult {
        result
    }

    func fetchVerification(visitId: String) async throws -> VerificationResult {
        result
    }

    func completeVisit(visitId: String, forcePass: ForcePassRecord?) async throws {}
}

private actor NoOpVisitRepository: VisitRepository {
    func fetchVisits() async throws -> [VisitSummary] { [] }
    func fetchObjectBrief(visitId: String) async throws -> ObjectBrief {
        ObjectBrief(
            visitId: visitId,
            objectSummary: nil,
            jobDescription: "",
            jobTypes: [.pv],
            buildingType: nil,
            constructionYear: nil,
            eraLabel: nil,
            collectedNotes: [],
            priorRiskHints: [],
            pinnedPhotos: [],
            isFirstTechnicalVisit: true
        )
    }
    func updateVisitStatus(visitId: String, status: VisitStatus) async {}
}

final class FieldReadinessTests: XCTestCase {
    private func makeFakeSession() -> URLSession {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [FakeURLProtocol.self]
        return URLSession(configuration: config)
    }

    override func tearDown() {
        FakeURLProtocol.reset()
        super.tearDown()
    }

    // MARK: - Task 1: Real Upload Transport

    func testPhotoUploadTransport202MarksSyncedWithMultipartAndHeaders() async throws {
        FakeURLProtocol.reset()
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-u202-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        FakeURLProtocol.handler = { request in
            let response = HTTPURLResponse(
                url: request.url!,
                statusCode: 202,
                httpVersion: nil,
                headerFields: nil
            )!
            return (response, Data(#"{"status":"accepted"}"#.utf8))
        }

        let store = LocalStorageStore(rootURL: tempRoot)
        let client = APIClient(
            session: makeFakeSession(),
            baseURLProvider: { URL(string: "http://127.0.0.1:8000")! },
            tokenProvider: { "test-bearer-token" }
        )
        let transport = LiveUploadJobTransport.makeLiveTransport(
            apiClient: client,
            store: store,
            transcriptionServiceProvider: { MockVoiceTranscriptionService() },
            voiceLanguageProvider: { .en }
        )
        let queue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false, transport: transport)

        let photo = try await queue.enqueuePhoto(
            visitId: "visit-42",
            slotId: "meter_cabinet_open",
            jpegData: MockCameraService.makeStubJPEG(),
            filename: "meter.jpg",
            category: .meterCabinet,
            source: .manualCamera,
            sharpnessScore: 120
        )

        await queue.flushPendingJobs()

        let jobs = await queue.allJobs()
        XCTAssertEqual(jobs.count, 1)
        XCTAssertEqual(jobs[0].state, .synced)
        XCTAssertNil(jobs[0].lastError)

        let snap = await queue.currentSnapshot()
        XCTAssertEqual(snap.pendingCount, 0)
        XCTAssertEqual(snap.failedCount, 0)
        XCTAssertEqual(snap.uploadedCount, 1)
        XCTAssertEqual(SyncStatusFormatter.statusText(for: snap), "Uploaded")

        let req = try XCTUnwrap(FakeURLProtocol.recordedRequests.first)
        XCTAssertEqual(req.httpMethod, "POST")
        XCTAssertEqual(req.url?.path, "/api/visits/visit-42/photos")
        XCTAssertEqual(req.value(forHTTPHeaderField: "Authorization"), "Bearer test-bearer-token")
        XCTAssertEqual(req.value(forHTTPHeaderField: "Idempotency-Key"), photo.id)
        XCTAssertTrue(req.value(forHTTPHeaderField: "Content-Type")?.hasPrefix("multipart/form-data; boundary=") == true)

        let bodyString = String(decoding: FakeURLProtocol.recordedBodies[0], as: UTF8.self)
        XCTAssertTrue(bodyString.contains("name=\"hint_part_id\""))
        XCTAssertTrue(bodyString.contains("meter_cabinet_open"))
        XCTAssertTrue(bodyString.contains("name=\"file\""))
        XCTAssertTrue(bodyString.contains("Content-Type: image/jpeg"))
    }

    func testPhotoUploadTransport401KeepsJobPendingAndResumesAfterSignIn() async throws {
        FakeURLProtocol.reset()
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-u401-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        final class ServerState: @unchecked Sendable {
            var acceptsToken = false
        }
        final class RejectedTokens: @unchecked Sendable {
            private let lock = NSLock()
            private var values: [String?] = []
            func append(_ value: String?) { lock.withLock { values.append(value) } }
            var all: [String?] { lock.withLock { values } }
        }
        let server = ServerState()
        let rejected = RejectedTokens()

        FakeURLProtocol.handler = { request in
            if server.acceptsToken {
                let response = HTTPURLResponse(url: request.url!, statusCode: 202, httpVersion: nil, headerFields: nil)!
                return (response, Data(#"{"status":"accepted"}"#.utf8))
            }
            let response = HTTPURLResponse(url: request.url!, statusCode: 401, httpVersion: nil, headerFields: nil)!
            return (response, Data(#"{"detail":"Unauthorized"}"#.utf8))
        }

        let store = LocalStorageStore(rootURL: tempRoot)
        let client = APIClient(
            session: makeFakeSession(),
            baseURLProvider: { URL(string: "http://127.0.0.1:8000")! },
            tokenProvider: { "expired-token" },
            unauthorizedHandler: { rejected.append($0) }
        )
        let transport = LiveUploadJobTransport.makeLiveTransport(
            apiClient: client,
            store: store,
            transcriptionServiceProvider: { MockVoiceTranscriptionService() },
            voiceLanguageProvider: { .en }
        )
        let queue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false, transport: transport)

        _ = try await queue.enqueuePhoto(
            visitId: "visit-401",
            slotId: "roof_overview",
            jpegData: MockCameraService.makeStubJPEG(),
            filename: "roof.jpg",
            category: .roofOverview,
            source: .manualCamera,
            sharpnessScore: 100
        )

        await queue.flushPendingJobs()
        XCTAssertEqual(FakeURLProtocol.recordedRequests.count, 1)
        XCTAssertEqual(rejected.all, ["expired-token"])

        // Paused until sign-in: no retry loop against a server that keeps saying 401.
        await queue.flushPendingJobs()
        XCTAssertEqual(FakeURLProtocol.recordedRequests.count, 1)

        var jobs = await queue.allJobs()
        XCTAssertEqual(jobs[0].state, .capturedOffline)
        XCTAssertFalse(jobs[0].isPermanentFailure)
        let waitingSnapshot = await queue.currentSnapshot()
        XCTAssertEqual(waitingSnapshot.pendingCount, 1)
        XCTAssertEqual(waitingSnapshot.failedCount, 0)
        let isWaiting = await queue.isWaitingForSignIn
        XCTAssertTrue(isWaiting)

        server.acceptsToken = true
        await queue.resumeAfterSignIn()

        jobs = await queue.allJobs()
        XCTAssertEqual(jobs[0].state, .synced)
        XCTAssertEqual(FakeURLProtocol.recordedRequests.count, 2)
    }

    func testPhotoUploadTransport500SchedulesBackoffRetry() async throws {
        FakeURLProtocol.reset()
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-u500-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        FakeURLProtocol.handler = { request in
            let response = HTTPURLResponse(url: request.url!, statusCode: 500, httpVersion: nil, headerFields: nil)!
            return (response, Data(#"{"detail":"Internal error"}"#.utf8))
        }

        let store = LocalStorageStore(rootURL: tempRoot)
        let client = APIClient(
            session: makeFakeSession(),
            baseURLProvider: { URL(string: "http://127.0.0.1:8000")! },
            tokenProvider: { "valid-token" }
        )
        let transport = LiveUploadJobTransport.makeLiveTransport(
            apiClient: client,
            store: store,
            transcriptionServiceProvider: { MockVoiceTranscriptionService() },
            voiceLanguageProvider: { .en }
        )
        let queue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false, transport: transport)

        _ = try await queue.enqueuePhoto(
            visitId: "visit-500",
            slotId: nil,
            jpegData: MockCameraService.makeStubJPEG(),
            filename: "extra.jpg",
            category: .other,
            source: .manualCamera,
            sharpnessScore: 100
        )

        await queue.flushPendingJobs()

        let jobs = await queue.allJobs()
        XCTAssertEqual(jobs[0].state, .failed)
        XCTAssertFalse(jobs[0].isPermanentFailure)
        XCTAssertEqual(jobs[0].attemptCount, 1)
        XCTAssertNotNil(jobs[0].nextRetryAt)
        XCTAssertTrue((jobs[0].nextRetryAt ?? .distantPast) > Date())
    }

    // MARK: - Task 2: Upload-Before-Sync Order

    func testSubmitAuditFlushesPhotoUploadsBeforePostingSyncBatch() async throws {
        FakeURLProtocol.reset()
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-order-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        FakeURLProtocol.handler = { request in
            let path = request.url?.path ?? ""
            if path.hasSuffix("/photos") {
                let resp = HTTPURLResponse(url: request.url!, statusCode: 202, httpVersion: nil, headerFields: nil)!
                return (resp, Data(#"{"status":"accepted"}"#.utf8))
            } else if path.hasSuffix("/sync") {
                let resp = HTTPURLResponse(url: request.url!, statusCode: 200, httpVersion: nil, headerFields: nil)!
                return (resp, Data(#"{"followups":[]}"#.utf8))
            } else {
                let resp = HTTPURLResponse(url: request.url!, statusCode: 200, httpVersion: nil, headerFields: nil)!
                let checklistJSON = #"{"contract_version":"1.0.0","visit_id":"v-order","checklist_id":"cl-1","flags":[]}"#
                return (resp, Data(checklistJSON.utf8))
            }
        }

        let store = LocalStorageStore(rootURL: tempRoot)
        let client = APIClient(
            session: makeFakeSession(),
            baseURLProvider: { URL(string: "http://127.0.0.1:8000")! },
            tokenProvider: { "token-order" }
        )
        let transport = LiveUploadJobTransport.makeLiveTransport(
            apiClient: client,
            store: store,
            transcriptionServiceProvider: { MockVoiceTranscriptionService() },
            voiceLanguageProvider: { .en }
        )
        let queue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false, transport: transport)
        let liveServices = LiveBackendServices(
            client: client,
            store: store,
            flushBeforeSync: { visitId in
                await queue.flushPendingJobs(forVisitId: visitId)
            }
        )

        let photo = try await queue.enqueuePhoto(
            visitId: "v-order",
            slotId: "meter_cabinet_open",
            jpegData: MockCameraService.makeStubJPEG(),
            filename: "meter.jpg",
            category: .meterCabinet,
            source: .manualCamera,
            sharpnessScore: 110
        )

        let checklist = AuditChecklist(
            id: "cl-1",
            visitId: "v-order",
            jobTypes: [.pv],
            templateName: "PV",
            fetchedAt: Date(),
            zones: []
        )

        _ = try await liveServices.submitAudit(
            visitId: "v-order",
            checklist: checklist,
            photos: [photo],
            audioNotes: [],
            draftFacts: []
        )

        let paths = FakeURLProtocol.recordedRequests.compactMap { $0.url?.path }
        let photoIndex = try XCTUnwrap(paths.firstIndex(of: "/api/visits/v-order/photos"))
        let syncIndex = try XCTUnwrap(paths.firstIndex(of: "/api/visits/v-order/sync"))
        XCTAssertLessThan(photoIndex, syncIndex, "Photo upload must execute before /sync")
    }

    // MARK: - Task 3: Honest Status Text

    func testSyncStatusFormatterNeverClaimsSyncedBeforeAck() {
        let idle = SyncQueueSnapshot.idle
        XCTAssertEqual(SyncStatusFormatter.statusText(for: idle), "Waiting to upload (0)")
        XCTAssertFalse(SyncStatusFormatter.statusText(for: idle).localizedCaseInsensitiveContains("synced"))

        let waiting = SyncQueueSnapshot(
            isOnline: true,
            pendingCount: 3,
            syncingCount: 0,
            failedCount: 0,
            uploadedCount: 0,
            lastSyncedAt: nil
        )
        XCTAssertEqual(SyncStatusFormatter.statusText(for: waiting), "Waiting to upload (3)")

        let uploading = SyncQueueSnapshot(
            isOnline: true,
            pendingCount: 2,
            syncingCount: 1,
            failedCount: 0,
            uploadedCount: 0,
            lastSyncedAt: nil
        )
        XCTAssertEqual(SyncStatusFormatter.statusText(for: uploading), "Uploading")

        let failed = SyncQueueSnapshot(
            isOnline: true,
            pendingCount: 0,
            syncingCount: 0,
            failedCount: 1,
            uploadedCount: 0,
            lastSyncedAt: nil,
            lastFailureReason: "Check API token in Settings"
        )
        XCTAssertEqual(SyncStatusFormatter.statusText(for: failed), "Failed: Check API token in Settings")

        let uploaded = SyncQueueSnapshot(
            isOnline: true,
            pendingCount: 0,
            syncingCount: 0,
            failedCount: 0,
            uploadedCount: 2,
            lastSyncedAt: Date()
        )
        XCTAssertEqual(SyncStatusFormatter.statusText(for: uploaded), "Uploaded")
    }

    // MARK: - Task 4: Follow-Up Speech Selection & Mute/Recording Guards

    @MainActor
    func testFollowUpSpeechSelectionAndSynthesizerGuards() async {
        let retakeIssue = VerificationIssue(
            id: "retake-1",
            kind: .retakePhoto,
            severity: .warning,
            title: "Blurry Meter Photo",
            instruction: "Please retake the meter cabinet photo with better lighting.",
            reasonDetail: "blurry",
            slotId: "meter_open",
            zoneId: "z1",
            itemId: nil,
            photoId: nil,
            blocking: true,
            isResolved: false
        )
        let missingIssue = VerificationIssue(
            id: "missing-1",
            kind: .missingItem,
            severity: .warning,
            title: "Missing HAK",
            instruction: "Take a photo of the main house connection box.",
            reasonDetail: nil,
            slotId: "hak_photo",
            zoneId: "z1",
            itemId: nil,
            photoId: nil,
            blocking: true,
            isResolved: false
        )
        let actionResult = VerificationResult(
            visitId: "v-speech",
            checkedAt: Date(),
            outcome: .actionRequired,
            summaryMessage: "2 items need attention",
            issues: [missingIssue, retakeIssue]
        )

        // Prioritizes retake issues over missing issues
        XCTAssertEqual(
            FollowUpSpeechSelector.topSpokenPrompt(for: actionResult),
            "Please retake the meter cabinet photo with better lighting."
        )

        // 1. Speaks in English + triggers warning haptic when unmuted and not recording
        let fakeSynth = FakeSpeechSynthesizer()
        var persistedMuted = false
        var haptics: [UINotificationFeedbackGenerator.FeedbackType] = []
        let vm = AuditReviewViewModel(
            visitId: "v-speech",
            syncService: StubAuditSyncService(result: actionResult),
            visitRepository: NoOpVisitRepository(),
            speechSynthesizer: fakeSynth,
            isMutedProvider: { persistedMuted },
            setMutedHandler: { persistedMuted = $0 },
            isRecordingProvider: { false },
            hapticHandler: { haptics.append($0) }
        )

        let checklist = AuditChecklist(id: "c", visitId: "v-speech", jobTypes: [.pv], templateName: "PV", fetchedAt: Date(), zones: [])
        await vm.runSubmission(checklist: checklist, photos: [], audioNotes: [], draftFacts: [])

        XCTAssertEqual(fakeSynth.spokenUtterances.count, 1)
        XCTAssertEqual(fakeSynth.spokenUtterances[0].text, "Please retake the meter cabinet photo with better lighting.")
        XCTAssertEqual(fakeSynth.spokenUtterances[0].language, "en-US")
        XCTAssertEqual(haptics, [.warning])

        // Muting persists and stops speech
        vm.toggleSpeechMute()
        XCTAssertTrue(vm.isSpeechMuted)
        XCTAssertTrue(persistedMuted)
        XCTAssertEqual(fakeSynth.stopCount, 1)

        // 2. Does NOT speak while recording
        let recordingSynth = FakeSpeechSynthesizer()
        let vmRecording = AuditReviewViewModel(
            visitId: "v-speech",
            syncService: StubAuditSyncService(result: actionResult),
            visitRepository: NoOpVisitRepository(),
            speechSynthesizer: recordingSynth,
            isMutedProvider: { false },
            setMutedHandler: { _ in },
            isRecordingProvider: { true },
            hapticHandler: { _ in }
        )
        await vmRecording.runSubmission(checklist: checklist, photos: [], audioNotes: [], draftFacts: [])
        XCTAssertTrue(recordingSynth.spokenUtterances.isEmpty)
    }

    // MARK: - Task 7: Interruptions (Background + Phone Call)

    @MainActor
    func testBackgroundAndAudioInterruptionStopsRecordingAndPersistsSnapshot() async throws {
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-int-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        let store = LocalStorageStore(rootURL: tempRoot)
        let mockService = MockVisitService(store: store)
        let queue = DefaultOfflineQueueService(
            store: store,
            startNetworkMonitor: false,
            transport: LiveUploadJobTransport.makeMockTransport()
        )
        let checklist = AuditChecklist(id: "cl-int", visitId: "v-int", jobTypes: [.pv], templateName: "PV", fetchedAt: Date(), zones: [])
        let vm = AuditSessionViewModel(
            visitId: "v-int",
            initialMode: .auto,
            checklist: checklist,
            checklistService: mockService,
            offlineQueue: queue,
            cameraService: MockCameraService(),
            audioRecorder: MockAudioRecorderService(),
            visionService: MockOnDeviceVisionEngine()
        )

        await vm.toggleAudioRecording(zoneId: "z1", slotId: nil)
        XCTAssertTrue(vm.isRecordingAudio)

        await vm.handleAudioSessionInterruption(type: .began)
        XCTAssertFalse(vm.isRecordingAudio)
        XCTAssertEqual(vm.audioNotes.count, 1)

        let savedSnapshot = await queue.loadSessionSnapshot(visitId: "v-int")
        XCTAssertEqual(savedSnapshot?.audioNotes.count, 1)
    }

    // MARK: - Task 8: Storage Warning

    func testLowStorageWarningTriggersBelowOneGigabyte() {
        XCTAssertNotNil(DeviceStorageCheck.lowSpaceWarningMessage(availableBytes: 500 * 1_048_576))
        XCTAssertNil(DeviceStorageCheck.lowSpaceWarningMessage(availableBytes: 2 * 1_073_741_824))
    }

    // MARK: - Task 9: Thermal / Low Power Routing & Wi-Fi Only Download

    func testVisionRouterSkipsGemmaOnSeriousThermalOrLowPowerMode() {
        let gemma = StubVisionEngine(engineName: "Gemma", isReady: true)
        let ocr = StubVisionEngine(engineName: "Apple Vision OCR", isReady: true)
        let mock = StubVisionEngine(engineName: "Mock", isReady: true)

        let nominalRouter = OnDeviceVisionRouter(
            preferenceProvider: { .auto },
            gemmaEngine: gemma,
            appleVisionEngine: ocr,
            mockEngine: mock,
            thermalStateProvider: { .nominal },
            lowPowerModeProvider: { false }
        )
        XCTAssertEqual(nominalRouter.engineName, "Gemma")

        let seriousThermalRouter = OnDeviceVisionRouter(
            preferenceProvider: { .auto },
            gemmaEngine: gemma,
            appleVisionEngine: ocr,
            mockEngine: mock,
            thermalStateProvider: { .serious },
            lowPowerModeProvider: { false }
        )
        XCTAssertEqual(seriousThermalRouter.engineName, "Apple Vision OCR")

        let criticalThermalRouter = OnDeviceVisionRouter(
            preferenceProvider: { .gemmaLiteRT },
            gemmaEngine: gemma,
            appleVisionEngine: ocr,
            mockEngine: mock,
            thermalStateProvider: { .critical },
            lowPowerModeProvider: { false }
        )
        XCTAssertEqual(criticalThermalRouter.engineName, "Apple Vision OCR")

        let lowPowerRouter = OnDeviceVisionRouter(
            preferenceProvider: { .auto },
            gemmaEngine: gemma,
            appleVisionEngine: ocr,
            mockEngine: mock,
            thermalStateProvider: { .nominal },
            lowPowerModeProvider: { true }
        )
        XCTAssertEqual(lowPowerRouter.engineName, "Apple Vision OCR")

        let wifiConfig = GemmaRuntimeGuard.makeWifiOnlyDownloadConfiguration()
        XCTAssertFalse(wifiConfig.allowsCellularAccess)
        XCTAssertFalse(wifiConfig.allowsExpensiveNetworkAccess)
    }
}
