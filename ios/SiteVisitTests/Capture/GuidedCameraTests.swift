import XCTest
@testable import SiteVisit

@MainActor
final class GuidedCameraTests: XCTestCase {
    private func makeSlot(id: String, category: EquipmentCategory?) -> ChecklistSlot {
        ChecklistSlot(
            id: id, zoneId: "z1", title: "Meter cabinet (open)", prompt: "Photo", hint: nil, kind: .photo,
            required: true, targetCategory: category, factKeys: [], choices: [], unit: nil, status: .pending,
            capturedPhotoIds: [], textAnswer: nil, selectedChoice: nil, numericAnswer: nil, skipReason: nil
        )
    }

    private func makeViewModel(tempName: String, localVision: Bool = false) -> (AuditSessionViewModel, URL) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-cam-\(tempName)-\(UUID().uuidString)")
        let store = LocalStorageStore(rootURL: root)
        let queue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false)
        let checklist = AuditChecklist(
            id: "cl-cam", visitId: "v-cam", jobTypes: [.pv], templateName: "Cam", fetchedAt: Date(),
            zones: [ChecklistZone(id: "z1", title: "Electrical", order: 1, slots: [
                makeSlot(id: "meter_open", category: .meterCabinet),
                makeSlot(id: "hak_photo", category: .houseConnectionBox)
            ])]
        )
        let vm = AuditSessionViewModel(
            visitId: "v-cam",
            initialMode: .manual,
            checklist: checklist,
            checklistService: MockVisitService(store: store),
            offlineQueue: queue,
            cameraService: MockCameraService(),
            audioRecorder: MockAudioRecorderService(),
            visionService: MockOnDeviceVisionEngine(),
            localVisionEnabledProvider: { localVision }
        )
        return (vm, root)
    }

    // MARK: - Status text

    func testStatusMirrorsCoachStateInPlainWords() {
        let phrase = CameraStatusMapper.pointPhrase(for: makeSlot(id: "s", category: .meterCabinet))
        XCTAssertEqual(phrase, "Point at the meter cabinet")
        XCTAssertEqual(CameraStatusMapper.pointPhrase(for: makeSlot(id: "s", category: .other)), "Point at what the step asks for")

        func text(_ state: CaptureCoachUIState) -> String {
            CameraStatusMapper.status(
                aiState: state, autoSnapEnabled: true, autoSnapAvailable: true, cameraDenied: false, pointPhrase: phrase
            ).text
        }
        XCTAssertEqual(text(.scanning), "Point at the meter cabinet")
        XCTAssertEqual(text(.holdStill), "Hold still")
        XCTAssertEqual(text(.sharp), "Clear view, taking photo")
        XCTAssertEqual(text(.autoCaptured), "Photo taken")
        XCTAssertEqual(text(.cameraLost), "Camera stopped. Tap to try again.")
    }

    func testStatusIsManualWhenAutoIsOffOrUnavailable() {
        let off = CameraStatusMapper.status(
            aiState: .sharp, autoSnapEnabled: false, autoSnapAvailable: true, cameraDenied: false, pointPhrase: "x"
        )
        XCTAssertEqual(off.text, "Manual mode. Tap the shutter.")

        let unavailable = CameraStatusMapper.status(
            aiState: .scanning, autoSnapEnabled: true, autoSnapAvailable: false, cameraDenied: false, pointPhrase: "x"
        )
        XCTAssertEqual(unavailable.text, "Manual mode. Tap the shutter.")
        XCTAssertFalse(unavailable.systemImage.isEmpty)
    }

    func testCameraLostIsRetryableAndDeniedWinsOverEverything() {
        let lost = CameraStatusMapper.status(
            aiState: .cameraLost, autoSnapEnabled: false, autoSnapAvailable: true, cameraDenied: false, pointPhrase: "x"
        )
        XCTAssertTrue(lost.isRetryable)

        let denied = CameraStatusMapper.status(
            aiState: .cameraLost, autoSnapEnabled: true, autoSnapAvailable: true, cameraDenied: true, pointPhrase: "x"
        )
        XCTAssertFalse(denied.isRetryable)
        XCTAssertTrue(denied.text.hasPrefix("Camera is off"))
    }

    func testStatusTextHasNoJargonAndAlwaysAnIcon() {
        for state in [CaptureCoachUIState.scanning, .holdStill, .sharp, .autoCaptured, .triggerAlert, .cameraLost] {
            let status = CameraStatusMapper.status(
                aiState: state, autoSnapEnabled: true, autoSnapAvailable: true, cameraDenied: false, pointPhrase: "Point at the roof"
            )
            XCTAssertFalse(status.systemImage.isEmpty)
            let text = status.text.lowercased()
            for word in ["gemma", "vision", "ocr", "ai "] {
                XCTAssertFalse(text.contains(word), "\(text) contains \(word)")
            }
        }
    }

    // MARK: - Quality and review text

    func testQualityDecisionsUseWordsAndKeepAnywayNeedsASecondTry() {
        let good = PostShotQualityEvaluator.decide(sharpness: 140, meanLuma: 128, attempt: 1)
        XCTAssertTrue(good.passed)
        XCTAssertEqual(CameraReviewFormatter.qualityText(for: good), "Sharp and readable")

        let dark = PostShotQualityEvaluator.decide(sharpness: 140, meanLuma: 20, attempt: 1)
        XCTAssertEqual(dark.issue, .dark)
        XCTAssertEqual(CameraReviewFormatter.qualityText(for: dark), "Photo is too dark. Turn on the flashlight and retake it.")
        XCTAssertFalse(dark.canKeepAnyway)

        let bright = PostShotQualityEvaluator.decide(sharpness: 140, meanLuma: 250, attempt: 1)
        XCTAssertEqual(bright.issue, .overexposed)

        let blurry = PostShotQualityEvaluator.decide(sharpness: 10, meanLuma: 128, attempt: 2)
        XCTAssertEqual(blurry.issue, .blurry)
        XCTAssertTrue(blurry.canKeepAnyway)
    }

    func testQuickFactsAreReadable() {
        let facts = [
            OnDeviceDraftFact(key: "meter_cabinet.meter_type", value: "Ferraris", confidence: 0.8),
            OnDeviceDraftFact(key: "house_connection.main_fuse_label_captured", value: "true", confidence: 0.9),
            OnDeviceDraftFact(key: "meter_cabinet.age_class", value: "pre_1990", confidence: 0.8),
            OnDeviceDraftFact(key: "heating.type", value: " ", confidence: 0.8)
        ]
        XCTAssertEqual(CameraReviewFormatter.quickFacts(facts), ["Meter: Ferraris", "Meter age: Pre 1990"])
    }

    // MARK: - Review flow

    func testAutoSnapIsAvailableOnlyWhenTheEngineIsOn() {
        let (off, rootOff) = makeViewModel(tempName: "off", localVision: false)
        let (on, rootOn) = makeViewModel(tempName: "on", localVision: true)
        defer {
            try? FileManager.default.removeItem(at: rootOff)
            try? FileManager.default.removeItem(at: rootOn)
        }
        XCTAssertFalse(off.isAutoSnapAvailable)
        XCTAssertTrue(on.isAutoSnapAvailable)
    }

    func testManualPhotoIsSavedOnlyAfterUsePhotoAndOnlyOnce() async {
        let (vm, root) = makeViewModel(tempName: "manual")
        defer { try? FileManager.default.removeItem(at: root) }

        await vm.cameraDidAppear()
        await vm.captureForReview(slotId: "meter_open")
        XCTAssertNotNil(vm.cameraReview)
        XCTAssertEqual(vm.cameraCaptureCount, 1)
        XCTAssertEqual(vm.capturedPhotos.count, 0)

        let first = await vm.acceptCameraReview()
        let second = await vm.acceptCameraReview()
        XCTAssertTrue(first)
        XCTAssertFalse(second)
        XCTAssertEqual(vm.capturedPhotos.count, 1)
        XCTAssertEqual(vm.checklist.allSlots.first { $0.id == "meter_open" }?.status, .captured)
        vm.cameraDidClose()
    }

    func testRetakeDropsThePhotoWithoutSaving() async {
        let (vm, root) = makeViewModel(tempName: "retake")
        defer { try? FileManager.default.removeItem(at: root) }

        await vm.cameraDidAppear()
        await vm.captureForReview(slotId: "meter_open")
        vm.retakeFromCameraReview()
        XCTAssertNil(vm.cameraReview)
        XCTAssertEqual(vm.capturedPhotos.count, 0)
        vm.cameraDidClose()
    }

    func testNothingIsCapturedWhenTheCameraIsNotOnScreen() async {
        let (vm, root) = makeViewModel(tempName: "hidden")
        defer { try? FileManager.default.removeItem(at: root) }

        XCTAssertFalse(vm.isGuidedCameraPresented)
        vm.simulateAutoSnapForReview(slot: makeSlot(id: "meter_open", category: .meterCabinet))
        await vm.captureForReview(slotId: "meter_open")
        XCTAssertNil(vm.cameraReview)
        let saved = await vm.acceptCameraReview()
        XCTAssertFalse(saved)
        XCTAssertEqual(vm.capturedPhotos.count, 0)
    }

    func testClosingTheCameraDropsAnUnsavedPhoto() async {
        let (vm, root) = makeViewModel(tempName: "close")
        defer { try? FileManager.default.removeItem(at: root) }

        await vm.cameraDidAppear()
        XCTAssertTrue(vm.isGuidedCameraPresented)
        vm.simulateAutoSnapForReview(slot: makeSlot(id: "meter_open", category: .meterCabinet))
        XCTAssertEqual(vm.cameraReview?.origin, .auto)

        vm.cameraDidClose()
        XCTAssertFalse(vm.isGuidedCameraPresented)
        XCTAssertNil(vm.cameraReview)
        XCTAssertEqual(vm.capturedPhotos.count, 0)
    }

    func testAutoPhotoWaitsForReviewThenSavesWithFactsAsUnvalidated() async {
        let (vm, root) = makeViewModel(tempName: "auto")
        defer { try? FileManager.default.removeItem(at: root) }

        await vm.cameraDidAppear()
        vm.simulateAutoSnapForReview(slot: makeSlot(id: "meter_open", category: .meterCabinet))
        // A second automatic photo while one waits for review is ignored.
        vm.simulateAutoSnapForReview(slot: makeSlot(id: "hak_photo", category: .houseConnectionBox))
        XCTAssertEqual(vm.cameraReview?.slotId, "meter_open")
        XCTAssertEqual(vm.cameraCaptureCount, 1)
        XCTAssertEqual(vm.capturedPhotos.count, 0)

        _ = await vm.acceptCameraReview()
        XCTAssertEqual(vm.capturedPhotos.count, 1)
        XCTAssertEqual(vm.capturedPhotos.first?.source, .autoAI)
        XCTAssertEqual(vm.draftFacts.first?.isValidated, false)
        vm.cameraDidClose()
    }
}
