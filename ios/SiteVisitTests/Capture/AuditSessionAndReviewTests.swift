import XCTest
@testable import SiteVisit

private actor SpyAuditSyncService: AuditSyncService {
    var resultToReturn: VerificationResult?
    var shouldThrow = false
    private(set) var lastCompletedVisitId: String?
    private(set) var lastForcePass: ForcePassRecord?

    func setResult(_ result: VerificationResult?) {
        resultToReturn = result
    }

    func setShouldThrow(_ value: Bool) {
        shouldThrow = value
    }

    func submitAudit(
        visitId: String,
        checklist: AuditChecklist,
        photos: [CapturedPhoto],
        audioNotes: [AudioNote],
        draftFacts: [OnDeviceDraftFact]
    ) async throws -> VerificationResult {
        if shouldThrow { throw URLError(.notConnectedToInternet) }
        return resultToReturn ?? VerificationResult(
            visitId: visitId,
            checkedAt: Date(),
            outcome: .passed,
            summaryMessage: "Passed",
            issues: []
        )
    }

    func fetchVerification(visitId: String) async throws -> VerificationResult {
        try await submitAudit(visitId: visitId, checklist: AuditChecklist(id: "c", visitId: visitId, jobTypes: [.pv], templateName: "PV", fetchedAt: Date(), zones: []), photos: [], audioNotes: [], draftFacts: [])
    }

    func completeVisit(visitId: String, forcePass: ForcePassRecord?) async throws {
        lastCompletedVisitId = visitId
        lastForcePass = forcePass
    }
}

private actor SpyVisitStatusRepo: VisitRepository {
    private(set) var updatedStatuses: [String: VisitStatus] = [:]

    func fetchVisits() async throws -> [VisitSummary] { [] }
    func fetchObjectBrief(visitId: String) async throws -> ObjectBrief {
        ObjectBrief(visitId: visitId, objectSummary: nil, jobDescription: "", jobTypes: [.pv], buildingType: nil, constructionYear: nil, eraLabel: nil, collectedNotes: [], priorRiskHints: [], pinnedPhotos: [], isFirstTechnicalVisit: true)
    }
    func updateVisitStatus(visitId: String, status: VisitStatus) async {
        updatedStatuses[visitId] = status
    }
}

@MainActor
final class AuditSessionAndReviewTests: XCTestCase {
    private func makeTestChecklist() -> AuditChecklist {
        AuditChecklist(
            id: "cl-test",
            visitId: "v-test",
            jobTypes: [.pv],
            templateName: "PV Test",
            fetchedAt: Date(),
            zones: [
                ChecklistZone(
                    id: "z1",
                    title: "Electrical",
                    order: 1,
                    slots: [
                        ChecklistSlot(id: "meter_open", zoneId: "z1", title: "Meter", prompt: "Photo", hint: nil, kind: .photo, required: true, targetCategory: .meterCabinet, factKeys: [], choices: [], unit: nil, status: .pending, capturedPhotoIds: [], textAnswer: nil, selectedChoice: nil, numericAnswer: nil, skipReason: nil),
                        ChecklistSlot(id: "hak_photo", zoneId: "z1", title: "HAK", prompt: "Photo", hint: nil, kind: .photo, required: true, targetCategory: .houseConnectionBox, factKeys: [], choices: [], unit: nil, status: .pending, capturedPhotoIds: [], textAnswer: nil, selectedChoice: nil, numericAnswer: nil, skipReason: nil),
                    ]
                )
            ]
        )
    }

    func testAuditSessionModeSwitchAutoCaptureManualSkipAndAudio() async throws {
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-cap-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        let store = LocalStorageStore(rootURL: tempRoot)
        let mockService = MockVisitService(store: store)
        let offlineQueue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false)
        let vm = AuditSessionViewModel(
            visitId: "v-test",
            initialMode: .auto,
            checklist: makeTestChecklist(),
            checklistService: mockService,
            offlineQueue: offlineQueue,
            cameraService: MockCameraService(),
            audioRecorder: MockAudioRecorderService(),
            visionService: MockOnDeviceVisionEngine()
        )

        XCTAssertFalse(vm.canSubmit)

        // Auto-capture matches meter_open and tags draft fact isValidated == false
        await vm.handleAutoCapturedPhoto(
            jpegData: MockCameraService.makeStubJPEG(),
            category: .meterCabinet,
            sharpness: 130,
            facts: [OnDeviceDraftFact(key: "meter_cabinet.age_class", value: "pre_1990", confidence: 0.85, isValidated: true)]
        )
        XCTAssertTrue(vm.canSubmit)
        XCTAssertEqual(vm.capturedPhotos.count, 1)
        XCTAssertEqual(vm.checklist.allSlots.first { $0.id == "meter_open" }?.status, .captured)
        XCTAssertEqual(vm.draftFacts.first?.isValidated, false)

        // Unmatched category saves as extra photo without crashing
        await vm.handleAutoCapturedPhoto(
            jpegData: MockCameraService.makeStubJPEG(),
            category: .roofOverview,
            sharpness: 110,
            facts: []
        )
        XCTAssertEqual(vm.capturedPhotos.count, 2)
        XCTAssertNil(vm.capturedPhotos.last?.slotId)

        // Switch to Manual preserves everything
        vm.switchMode(to: .manual)
        XCTAssertEqual(vm.mode, .manual)
        XCTAssertEqual(vm.capturedPhotos.count, 2)

        // Manual preview + confirm captures hak_photo
        vm.setPendingPreview(jpegData: MockCameraService.makeStubJPEG(), for: "hak_photo")
        await vm.confirmPendingPhoto()
        XCTAssertEqual(vm.checklist.allSlots.first { $0.id == "hak_photo" }?.status, .captured)

        // Skip slot sets reason
        await vm.skipSlot(slotId: "hak_photo", reason: "Room locked")
        XCTAssertEqual(vm.checklist.allSlots.first { $0.id == "hak_photo" }?.status, .skipped)
        XCTAssertEqual(vm.checklist.allSlots.first { $0.id == "hak_photo" }?.skipReason, "Room locked")

        // Audio recording start & stop appends AudioNote and populates transcript via STT
        await vm.toggleAudioRecording(zoneId: "z1", slotId: nil)
        XCTAssertTrue(vm.isRecordingAudio)
        await vm.toggleAudioRecording(zoneId: "z1", slotId: nil)
        XCTAssertFalse(vm.isRecordingAudio)
        XCTAssertEqual(vm.audioNotes.count, 1)
        XCTAssertTrue(vm.audioNotes[0].localFilePath.hasSuffix(".wav"))
        XCTAssertNotNil(vm.audioNotes[0].transcriptPreview)
        XCTAssertFalse(vm.audioNotes[0].transcriptSegments.isEmpty)
        XCTAssertNil(vm.audioTranscriptionNotice)

        // Persisted session snapshot retains transcript + segments
        let snapshot = await offlineQueue.loadSessionSnapshot(visitId: "v-test")
        XCTAssertEqual(snapshot?.audioNotes.count, 1)
        XCTAssertEqual(snapshot?.audioNotes.first?.transcriptPreview, vm.audioNotes[0].transcriptPreview)
        XCTAssertEqual(snapshot?.audioNotes.first?.transcriptSegments.count, vm.audioNotes[0].transcriptSegments.count)
    }

    func testAudioRecordingFallsBackLocallyWhenTranscriptionFailsOrOffline() async throws {
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-stt-fallback-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        let store = LocalStorageStore(rootURL: tempRoot)
        let mockService = MockVisitService(store: store)
        let offlineQueue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false)
        let failingSTT = MockVoiceTranscriptionService(simulatedError: VoiceServiceError.transportFailure("No basement signal"))

        let vm = AuditSessionViewModel(
            visitId: "v-offline",
            initialMode: .manual,
            checklist: makeTestChecklist(),
            checklistService: mockService,
            offlineQueue: offlineQueue,
            cameraService: MockCameraService(),
            audioRecorder: MockAudioRecorderService(),
            visionService: MockOnDeviceVisionEngine(),
            voiceTranscriptionServiceProvider: { failingSTT },
            voiceLanguageProvider: { .de },
            isOfflineProvider: { false }
        )

        // 1. Transcription failure keeps WAV note saved offline + sets non-blocking notice
        await vm.toggleAudioRecording(zoneId: "z1", slotId: nil)
        await vm.toggleAudioRecording(zoneId: "z1", slotId: nil)

        XCTAssertEqual(vm.audioNotes.count, 1)
        XCTAssertEqual(vm.audioNotes[0].syncState, .capturedOffline)
        XCTAssertNil(vm.audioNotes[0].transcriptPreview)
        XCTAssertTrue(FileManager.default.fileExists(atPath: vm.audioNotes[0].resolvedFileURL.path))
        XCTAssertNotNil(vm.audioTranscriptionNotice)
        XCTAssertNil(vm.activeErrorMessage)

        // 2. Simulated offline mode skips STT completely while preserving WAV locally
        let vmOffline = AuditSessionViewModel(
            visitId: "v-sim-offline",
            initialMode: .manual,
            checklist: makeTestChecklist(),
            checklistService: mockService,
            offlineQueue: offlineQueue,
            cameraService: MockCameraService(),
            audioRecorder: MockAudioRecorderService(),
            visionService: MockOnDeviceVisionEngine(),
            voiceTranscriptionServiceProvider: { MockVoiceTranscriptionService() },
            voiceLanguageProvider: { .de },
            isOfflineProvider: { true }
        )

        await vmOffline.toggleAudioRecording(zoneId: "z1", slotId: nil)
        await vmOffline.toggleAudioRecording(zoneId: "z1", slotId: nil)

        XCTAssertEqual(vmOffline.audioNotes.count, 1)
        XCTAssertEqual(vmOffline.audioNotes[0].syncState, .capturedOffline)
        XCTAssertNil(vmOffline.audioNotes[0].transcriptPreview)
        XCTAssertTrue(vmOffline.audioNotes[0].localFilePath.hasSuffix(".wav"))
        XCTAssertNotNil(vmOffline.audioTranscriptionNotice)
    }

    func testAuditReviewStateTransitionsAndForcePassRules() async {
        let sync = SpyAuditSyncService()
        let repo = SpyVisitStatusRepo()
        let vm = AuditReviewViewModel(visitId: "v-review", syncService: sync, visitRepository: repo)
        let checklist = makeTestChecklist()

        // 1. Clean pass
        await vm.runSubmission(checklist: checklist, photos: [], audioNotes: [], draftFacts: [])
        XCTAssertEqual(vm.phase, .passed)
        let standardOK = await vm.confirmStandardFinish()
        XCTAssertTrue(standardOK)
        let statusStandard = await repo.updatedStatuses["v-review"]
        XCTAssertEqual(statusStandard, .submitted)
        let forcePassStandard = await sync.lastForcePass
        XCTAssertNil(forcePassStandard)

        // 2. Backend unavailable
        await sync.setShouldThrow(true)
        await vm.runSubmission(checklist: checklist, photos: [], audioNotes: [], draftFacts: [])
        XCTAssertEqual(vm.phase, .backendUnavailable)

        // 3. Action required + Force Pass validation
        await sync.setShouldThrow(false)
        await sync.setResult(
            VerificationResult(
                visitId: "v-review",
                checkedAt: Date(),
                outcome: .actionRequired,
                summaryMessage: "2 open",
                issues: [
                    VerificationIssue(id: "iss-1", kind: .retakePhoto, severity: .warning, title: "Blurry", instruction: "Retake", reasonDetail: nil, slotId: "meter_open", zoneId: nil, itemId: nil, photoId: nil, blocking: true, isResolved: false),
                    VerificationIssue(id: "iss-2", kind: .missingItem, severity: .warning, title: "Missing HAK", instruction: "Take", reasonDetail: nil, slotId: "hak_photo", zoneId: nil, itemId: nil, photoId: nil, blocking: true, isResolved: false),
                ]
            )
        )
        await vm.runSubmission(checklist: checklist, photos: [], audioNotes: [], draftFacts: [])
        XCTAssertEqual(vm.phase, .actionRequired)

        // Force Pass requires confirmation toggle
        XCTAssertFalse(vm.canConfirmForcePass)
        vm.forcePassConfirmed = true
        XCTAssertTrue(vm.canConfirmForcePass)

        // `.other` requires non-empty note
        vm.selectedForcePassReason = .other
        vm.forcePassNote = "   "
        XCTAssertFalse(vm.canConfirmForcePass)
        vm.forcePassNote = "Locked utility cellar, homeowner emailing photo"
        XCTAssertTrue(vm.canConfirmForcePass)

        let forceOK = await vm.confirmForcePass()
        XCTAssertTrue(forceOK)
        let statusForced = await repo.updatedStatuses["v-review"]
        XCTAssertEqual(statusForced, .forcePassed)
        let sentRecord = await sync.lastForcePass
        XCTAssertEqual(sentRecord?.overriddenIssueIds, ["iss-1", "iss-2"])
        XCTAssertEqual(sentRecord?.reason, .other)
    }

    func testNonBlockingIssuesDoNotHideStandardSubmit() async {
        let sync = SpyAuditSyncService()
        let vm = AuditReviewViewModel(visitId: "v-hint", syncService: sync, visitRepository: SpyVisitStatusRepo())
        await sync.setResult(
            VerificationResult(
                visitId: "v-hint",
                checkedAt: Date(),
                outcome: .actionRequired,
                summaryMessage: "1 blocking, 1 hint",
                issues: [
                    VerificationIssue(id: "conflict-1", kind: .conflict, severity: .warning, title: "Hot water", instruction: "Confirm", reasonDetail: nil, slotId: nil, zoneId: nil, itemId: nil, photoId: nil, blocking: true, isResolved: false),
                    VerificationIssue(id: "hint-1", kind: .riskFlag, severity: .info, title: "Hint", instruction: "Check", reasonDetail: nil, slotId: nil, zoneId: nil, itemId: nil, photoId: nil, blocking: false, isResolved: false),
                ]
            )
        )
        await vm.runSubmission(checklist: makeTestChecklist(), photos: [], audioNotes: [], draftFacts: [])
        XCTAssertEqual(vm.phase, .actionRequired)
        vm.resolveIssueLocally(issueId: "conflict-1")
        XCTAssertEqual(vm.phase, .passed, "only a non-blocking hint is left, so standard submit is offered")
    }

    func testAutoCapturedTagSavedInDescriptionAndManualHasNoCategoryOrDescription() async throws {
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-desc-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        let store = LocalStorageStore(rootURL: tempRoot)
        let mockService = MockVisitService(store: store)
        let offlineQueue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false)
        let vm = AuditSessionViewModel(
            visitId: "v-desc",
            initialMode: .auto,
            checklist: makeTestChecklist(),
            checklistService: mockService,
            offlineQueue: offlineQueue,
            cameraService: MockCameraService(),
            audioRecorder: MockAudioRecorderService(),
            visionService: MockOnDeviceVisionEngine()
        )

        await vm.handleAutoCapturedPhoto(
            jpegData: MockCameraService.makeStubJPEG(),
            subjectLabel: "Old meter cabinet",
            category: .meterCabinet,
            sharpness: 125,
            facts: []
        )
        XCTAssertEqual(vm.capturedPhotos.count, 1)
        XCTAssertEqual(vm.capturedPhotos[0].description, "Old meter cabinet")
        XCTAssertEqual(vm.capturedPhotos[0].dynamicLabel, "Old meter cabinet")

        await vm.captureManualPhoto(jpegData: MockCameraService.makeStubJPEG(), for: nil)
        XCTAssertEqual(vm.capturedPhotos.count, 2)
        XCTAssertNil(vm.capturedPhotos[1].slotId)
        XCTAssertNil(vm.capturedPhotos[1].detectedCategory)
        XCTAssertNil(vm.capturedPhotos[1].description)
        XCTAssertNil(vm.capturedPhotos[1].dynamicLabel)

        let batch = SyncBatchEncoder.buildBatch(
            checklist: vm.checklist,
            photos: vm.capturedPhotos,
            audioNotes: [],
            draftFacts: []
        )
        XCTAssertEqual(batch.photos[0].description, "Old meter cabinet")
        XCTAssertNil(batch.photos[1].description)
    }
}

@MainActor
final class ReviewErrorMessageTests: XCTestCase {
    func testOfflineErrorIsPlainSentence() {
        let msg = AuditReviewViewModel.plainMessage(for: URLError(.notConnectedToInternet))
        XCTAssertFalse(msg.contains("NSURLErrorDomain"))
        XCTAssertTrue(msg.contains("saved on this iPhone"))
    }
}
