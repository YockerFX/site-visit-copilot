import AVFoundation
import Foundation
import Observation
import UIKit

struct PendingPhotoPreview: Equatable, Sendable {
    let data: Data
    let slotId: String?
}

@MainActor
@Observable
final class AuditSessionViewModel {
    let visitId: String
    var mode: CaptureMode
    var autoSnapEnabled = true
    private(set) var checklist: AuditChecklist
    private(set) var capturedPhotos: [CapturedPhoto] = []
    private(set) var audioNotes: [AudioNote] = []
    private(set) var draftFacts: [OnDeviceDraftFact] = []
    private(set) var activeAlertMessage: String?
    private(set) var aiBannerText: String = "Point the camera at the meter cabinet, heat pump, or roof"
    private(set) var aiState: CaptureCoachUIState = .scanning
    private(set) var debugStatusLine: String = "Starting camera..."
    private(set) var isRecordingAudio = false
    private(set) var isTranscribingAudio = false
    private(set) var audioTranscriptionNotice: String?
    private(set) var audioDurationSeconds: TimeInterval = 0
    private(set) var audioMeterLevel: Float = 0
    private(set) var activeRecordingZoneId: String?
    private(set) var isTorchEnabled = false
    private(set) var cameraAuthorizationDenied = false
    private(set) var activeErrorMessage: String?

    var focusedSlotId: String?
    private(set) var plannerRequests: [VerificationIssue] = []
    private(set) var lastStepConfirmationMessage: String?
    /// Neutral one-line note shown above the step, for example "Nothing captured yet."
    var stepNotice: String?
    private(set) var postShotDecision: PostShotDecision?
    private(set) var slotCaptureAttempts: [String: Int] = [:]
    private(set) var lastTalkReadBack: String?
    private(set) var liveTranscriptText: String?
    private(set) var isSpeechMuted: Bool

    var activeSlotForCamera: ChecklistSlot?
    /// True only while the guided camera is on screen. Auto-snap is allowed only then.
    private(set) var isCameraPresented = false
    /// A taken photo waiting for "Use photo" or "Retake photo". Not saved yet.
    private(set) var cameraReview: CameraReview?
    /// Counts taken photos so the camera view can flash once per photo.
    private(set) var cameraCaptureCount = 0
    private(set) var isSavingCameraReview = false
    var pendingPreviewPhoto: PendingPhotoPreview?
    var inspectingPhoto: CapturedPhoto?
    var skipTargetSlot: ChecklistSlot?

    var currentStepSlot: ChecklistSlot? {
        GuidedStepPlanner.nextActionableSlot(in: checklist, preferredSlotId: focusedSlotId)
    }

    var stepProgress: (completed: Int, total: Int) {
        GuidedStepPlanner.progress(for: checklist)
    }

    var canSubmit: Bool {
        !capturedPhotos.isEmpty || !audioNotes.isEmpty || checklist.completedAnyCount > 0
    }

    var cameraService: CameraService { _cameraService }

    /// Automatic photos need a working on-device engine and camera access. Otherwise the camera is manual only.
    var isAutoSnapAvailable: Bool {
        visionService.isReady && !cameraAuthorizationDenied
    }

    var cameraStatusErrorMessage: String? { activeErrorMessage }

    private let checklistService: ChecklistService
    private let offlineQueue: OfflineQueueService
    private let _cameraService: CameraService
    private let audioRecorder: AudioRecorderService
    private let coordinator: AutoCaptureCoordinator
    private let visionService: OnDeviceVisionService
    private let voiceTranscriptionServiceProvider: () -> VoiceTranscriptionService
    private let voiceLanguageProvider: () -> VoiceLanguage
    private let isOfflineProvider: () -> Bool
    private let syncService: AuditSyncService?
    private let speechSynthesizer: SpeechSynthesizing
    private let setMutedHandler: (Bool) -> Void
    private let hapticNotification: @MainActor (UINotificationFeedbackGenerator.FeedbackType) -> Void
    private let hapticImpact: @MainActor (UIImpactFeedbackGenerator.FeedbackStyle) -> Void

    private var coachTickTask: Task<Void, Never>?
    private var audioPollingTask: Task<Void, Never>?

    init(
        visitId: String,
        initialMode: CaptureMode = .auto,
        checklist: AuditChecklist,
        checklistService: ChecklistService,
        offlineQueue: OfflineQueueService,
        cameraService: CameraService,
        audioRecorder: AudioRecorderService,
        visionService: OnDeviceVisionService,
        voiceTranscriptionServiceProvider: @escaping () -> VoiceTranscriptionService = { MockVoiceTranscriptionService() },
        voiceLanguageProvider: @escaping () -> VoiceLanguage = { .de },
        isOfflineProvider: @escaping () -> Bool = { false },
        seedFacts: [String: String] = [:],
        syncService: AuditSyncService? = nil,
        speechSynthesizer: SpeechSynthesizing? = nil,
        isMutedProvider: () -> Bool = { false },
        setMutedHandler: @escaping (Bool) -> Void = { _ in },
        hapticNotification: (@MainActor (UINotificationFeedbackGenerator.FeedbackType) -> Void)? = nil,
        hapticImpact: (@MainActor (UIImpactFeedbackGenerator.FeedbackStyle) -> Void)? = nil
    ) {
        self.visitId = visitId
        self.mode = initialMode
        self.checklist = checklist
        self.checklistService = checklistService
        self.offlineQueue = offlineQueue
        self._cameraService = cameraService
        self.audioRecorder = audioRecorder
        self.visionService = visionService
        self.voiceTranscriptionServiceProvider = voiceTranscriptionServiceProvider
        self.voiceLanguageProvider = voiceLanguageProvider
        self.isOfflineProvider = isOfflineProvider
        self.syncService = syncService
        self.speechSynthesizer = speechSynthesizer ?? AVSpeechSynthesizerAdapter()
        self.isSpeechMuted = isMutedProvider()
        self.setMutedHandler = setMutedHandler
        self.hapticNotification = hapticNotification ?? { type in
            UINotificationFeedbackGenerator().notificationOccurred(type)
        }
        self.hapticImpact = hapticImpact ?? { style in
            UIImpactFeedbackGenerator(style: style).impactOccurred()
        }
        self.coordinator = AutoCaptureCoordinator(
            checklist: checklist,
            visionService: visionService,
            seedFacts: seedFacts
        )

        wireHardwareCallbacks()
    }

    func loadPersistedSession() async {
        if let persistedChecklist = await checklistService.loadPersistedChecklist(visitId: visitId) {
            checklist = persistedChecklist
            coordinator.updateChecklist(persistedChecklist)
        }
        if let snapshot = await offlineQueue.loadSessionSnapshot(visitId: visitId) {
            capturedPhotos = snapshot.capturedPhotos
            audioNotes = snapshot.audioNotes
            draftFacts = snapshot.draftFacts
        }
    }

    func startCameraPipeline() async {
        await _cameraService.start()
        cameraAuthorizationDenied = _cameraService.authorizationDenied
        isTorchEnabled = _cameraService.isTorchEnabled
        coordinator.start(at: ProcessInfo.processInfo.systemUptime)

        coachTickTask?.cancel()
        coachTickTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(1))
                guard let self else { break }
                self.coordinator.tick(at: ProcessInfo.processInfo.systemUptime)
            }
        }
    }

    func stopCameraPipeline() {
        coachTickTask?.cancel()
        coachTickTask = nil
        coordinator.stop(at: ProcessInfo.processInfo.systemUptime)
        _cameraService.stop()
        isTorchEnabled = false
    }

    func switchMode(to newMode: CaptureMode) {
        mode = newMode
    }

    func toggleTorch() {
        let next = !isTorchEnabled
        _cameraService.setTorch(enabled: next)
        isTorchEnabled = next
    }

    func toggleAutoSnap() {
        autoSnapEnabled.toggle()
        syncCoordinatorAutoSnap()
        if !autoSnapEnabled {
            aiBannerText = "Auto photo paused. Tap the shutter to take a photo."
            aiState = .scanning
        } else {
            aiBannerText = "Point the camera at the meter cabinet, heat pump, or roof"
            aiState = .scanning
        }
    }

    /// The coordinator may snap only while the camera is visible, nothing waits for review and nothing is saving.
    private func syncCoordinatorAutoSnap() {
        let allowed = autoSnapEnabled
            && isAutoSnapAvailable
            && isCameraPresented
            && cameraReview == nil
            && !isSavingCameraReview
        coordinator.setAutoSnapEnabled(allowed)
    }

    // MARK: - Guided camera

    func cameraDidAppear() async {
        isCameraPresented = true
        cameraReview = nil
        activeErrorMessage = nil
        aiState = .scanning
        syncCoordinatorAutoSnap()
        await startCameraPipeline()
        // Closed while the camera was still starting: do not leave it running.
        if !isCameraPresented {
            stopCameraPipeline()
            return
        }
        syncCoordinatorAutoSnap()
    }

    func cameraDidClose() {
        isCameraPresented = false
        cameraReview = nil
        activeErrorMessage = nil
        syncCoordinatorAutoSnap()
        stopCameraPipeline()
    }

    func retryCameraAfterFailure() async {
        activeErrorMessage = nil
        aiState = .scanning
        await startCameraPipeline()
        syncCoordinatorAutoSnap()
    }

    /// Manual shutter: takes the photo and shows it for review. Nothing is saved until "Use photo".
    func captureForReview(slotId: String?) async {
        guard isCameraPresented, cameraReview == nil, !isSavingCameraReview else { return }
        stopSpeech()
        activeErrorMessage = nil
        do {
            let jpegData = try await _cameraService.captureStillPhoto()
            guard isCameraPresented, cameraReview == nil else { return }
            let category = slotId.flatMap { id in
                checklist.allSlots.first(where: { $0.id == id })?.targetCategory
            }
            stageCameraReview(
                jpegData: jpegData,
                slotId: slotId,
                origin: .manual,
                category: category,
                subjectLabel: nil,
                sharpness: 120.0,
                facts: []
            )
        } catch {
            activeErrorMessage = error.localizedDescription
        }
    }

    /// Simulator only: stands in for the coordinator's capture event so the review flow can be tried without a camera.
    func simulateAutoSnapForReview(slot: ChecklistSlot?) {
        guard isCameraPresented, cameraReview == nil, !isSavingCameraReview else { return }
        let category = slot?.targetCategory ?? .meterCabinet
        stageCameraReview(
            jpegData: MockCameraService.makeStubJPEG(label: category.shortLabel.uppercased()),
            slotId: slot?.id,
            origin: .auto,
            category: category,
            subjectLabel: nil,
            sharpness: 140.0,
            facts: [OnDeviceDraftFact(key: "meter_cabinet.meter_type", value: "Ferraris", confidence: 0.8)]
        )
    }

    private func stageCameraReview(
        jpegData: Data,
        slotId: String?,
        origin: CameraReview.Origin,
        category: EquipmentCategory?,
        subjectLabel: String?,
        sharpness: Double,
        facts: [OnDeviceDraftFact]
    ) {
        let key = slotId ?? "_unassigned"
        let attempt = (slotCaptureAttempts[key] ?? 0) + 1
        slotCaptureAttempts[key] = attempt
        // Without a live camera (simulator stub, unit tests) the picture is a placeholder, so judging it would be noise.
        let hasLiveCamera = _cameraService.previewSession != nil
        let decision = hasLiveCamera
            ? PostShotQualityEvaluator.evaluate(jpegData: jpegData, attempt: attempt)
            : PostShotQualityEvaluator.decide(sharpness: max(sharpness, 120.0), meanLuma: 128, attempt: attempt)
        cameraReview = CameraReview(
            jpegData: jpegData,
            slotId: slotId,
            origin: origin,
            category: category,
            subjectLabel: subjectLabel,
            sharpness: sharpness,
            facts: facts,
            decision: decision
        )
        cameraCaptureCount += 1
        syncCoordinatorAutoSnap()
        hapticImpact(.medium)
        if !decision.passed {
            hapticNotification(.warning)
            if let message = decision.message {
                speakTransition(message)
            }
        }
    }

    /// Saves the reviewed photo once. Returns false when there was nothing to save or it is not allowed yet.
    @discardableResult
    func acceptCameraReview(keepAnyway: Bool = false) async -> Bool {
        guard !isSavingCameraReview, let review = cameraReview else { return false }
        guard review.passedQuality || (keepAnyway && review.canKeepAnyway) else { return false }
        isSavingCameraReview = true
        cameraReview = nil
        syncCoordinatorAutoSnap()
        defer {
            isSavingCameraReview = false
            syncCoordinatorAutoSnap()
        }

        slotCaptureAttempts[review.slotId ?? "_unassigned"] = 0
        var savedSlotId: String? = review.slotId
        switch review.origin {
        case .manual:
            await captureManualPhoto(jpegData: review.jpegData, for: review.slotId, sharpness: review.decision.sharpness)
        case .auto:
            let before = capturedPhotos.count
            await handleAutoCapturedPhoto(
                jpegData: review.jpegData,
                slotId: review.slotId,
                subjectLabel: review.subjectLabel,
                category: review.category ?? .other,
                sharpness: review.sharpness,
                facts: review.facts
            )
            savedSlotId = capturedPhotos.count > before ? capturedPhotos.last?.slotId : nil
        }
        completeStepFeedback(forSlotId: savedSlotId)
        showPhotoSavedConfirmation(forSlotId: savedSlotId)
        return true
    }

    func retakeFromCameraReview() {
        guard let review = cameraReview else { return }
        if review.passedQuality {
            slotCaptureAttempts[review.slotId ?? "_unassigned"] = 0
        }
        cameraReview = nil
        aiState = .scanning
        coordinator.start(at: ProcessInfo.processInfo.systemUptime)
        syncCoordinatorAutoSnap()
    }

    private func showPhotoSavedConfirmation(forSlotId slotId: String?) {
        let title = slotId.flatMap { id in checklist.allSlots.first(where: { $0.id == id })?.displayTitle }
        let message = title.map { "Photo saved: \($0)" } ?? "Photo saved"
        lastStepConfirmationMessage = message
        Task { [weak self] in
            try? await Task.sleep(for: .seconds(4))
            guard let self, self.lastStepConfirmationMessage == message else { return }
            self.lastStepConfirmationMessage = nil
        }
    }

    func toggleSpeechMute() {
        isSpeechMuted.toggle()
        setMutedHandler(isSpeechMuted)
        if isSpeechMuted {
            speechSynthesizer.stopSpeaking()
        }
    }

    func stopSpeech() {
        speechSynthesizer.stopSpeaking()
    }

    func speakTransition(_ text: String) {
        guard !isSpeechMuted, !isRecordingAudio else { return }
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        speechSynthesizer.speak(trimmed, language: "en-US")
    }

    func loadPlannerRequests() async {
        guard let syncService else { return }
        guard let verification = try? await syncService.fetchVerification(visitId: visitId) else { return }
        plannerRequests = LeaveSiteGateBuilder.orderedIssues(verification.issues).filter(\.isPlannerRequest)
    }

    func focusStep(slotId: String?) {
        stopSpeech()
        focusedSlotId = slotId
        if let slot = currentStepSlot {
            speakTransition("Next: \(slot.title)")
        }
    }

    func triggerManualShutter(slotId: String? = nil) async {
        stopSpeech()
        do {
            let jpegData = try await _cameraService.captureStillPhoto()
            if let slotId {
                await evaluateAndStagePendingPhoto(jpegData: jpegData, for: slotId)
            } else {
                await captureManualPhoto(jpegData: jpegData, for: nil)
            }
        } catch {
            activeErrorMessage = error.localizedDescription
        }
    }

    func evaluateAndStagePendingPhoto(jpegData: Data, for slotId: String?) async {
        let key = slotId ?? "_unassigned"
        let attempt = (slotCaptureAttempts[key] ?? 0) + 1
        slotCaptureAttempts[key] = attempt
        let decision = PostShotQualityEvaluator.evaluate(jpegData: jpegData, attempt: attempt)
        if decision.passed {
            slotCaptureAttempts[key] = 0
            postShotDecision = nil
            pendingPreviewPhoto = nil
            activeSlotForCamera = nil
            await captureManualPhoto(jpegData: jpegData, for: slotId, sharpness: decision.sharpness)
            completeStepFeedback(forSlotId: slotId)
        } else {
            pendingPreviewPhoto = PendingPhotoPreview(data: jpegData, slotId: slotId)
            postShotDecision = decision
            hapticNotification(.warning)
            if let message = decision.message {
                speakTransition(message)
            }
        }
    }

    func keepAnywayPendingPhoto() async {
        guard let pending = pendingPreviewPhoto, postShotDecision?.canKeepAnyway == true else { return }
        let key = pending.slotId ?? "_unassigned"
        let sharpness = postShotDecision?.sharpness ?? 60.0
        slotCaptureAttempts[key] = 0
        postShotDecision = nil
        pendingPreviewPhoto = nil
        activeSlotForCamera = nil
        await captureManualPhoto(jpegData: pending.data, for: pending.slotId, sharpness: sharpness)
        completeStepFeedback(forSlotId: pending.slotId)
    }

    private func completeStepFeedback(forSlotId slotId: String?) {
        hapticNotification(.success)
        if let slotId, let slot = checklist.allSlots.first(where: { $0.id == slotId }) {
            let phrase = GuidedStepPlanner.doneSpokenPhrase(for: slot)
            lastStepConfirmationMessage = phrase
            stepNotice = nil
            speakTransition(phrase)
            if focusedSlotId == slotId {
                focusedSlotId = nil
            }
        }
    }

    func handleAutoCapturedPhoto(
        jpegData: Data,
        slotId: String? = nil,
        subjectLabel: String? = nil,
        category: EquipmentCategory,
        sharpness: Double,
        facts: [OnDeviceDraftFact]
    ) async {
        let matchingSlotId = slotId ?? checklist.allSlots.first { slot in
            slot.kind == .photo
                && slot.targetCategory == category
                && (slot.status == .pending || slot.status == .retakeNeeded)
        }?.id

        do {
            var photo = try await offlineQueue.enqueuePhoto(
                visitId: visitId,
                slotId: matchingSlotId,
                jpegData: jpegData,
                filename: "auto-\(category.rawValue)-\(UUID().uuidString).jpg",
                category: category,
                source: .autoAI,
                sharpnessScore: sharpness
            )
            photo.dynamicLabel = subjectLabel
            capturedPhotos.append(photo)

            if let slotId = matchingSlotId {
                markSlotCaptured(slotId: slotId, photoId: photo.id)
            }

            let untrustedFacts = facts.map { fact in
                OnDeviceDraftFact(
                    id: fact.id,
                    key: fact.key,
                    value: fact.value,
                    confidence: fact.confidence,
                    sourcePhotoId: photo.id,
                    readableText: fact.readableText,
                    capturedAt: fact.capturedAt,
                    isValidated: false
                )
            }
            draftFacts.append(contentsOf: untrustedFacts)

            aiState = .autoCaptured
            aiBannerText = "Photo saved: \(subjectLabel ?? category.displayName)"
            UINotificationFeedbackGenerator().notificationOccurred(.success)

            await persistAll()
        } catch {
            activeErrorMessage = error.localizedDescription
        }
    }

    func captureManualPhoto(jpegData: Data, for slotId: String?, sharpness: Double = 120.0) async {
        let slotCategory = slotId.flatMap { id in
            checklist.allSlots.first(where: { $0.id == id })?.targetCategory
        }

        do {
            let photo = try await offlineQueue.enqueuePhoto(
                visitId: visitId,
                slotId: slotId,
                jpegData: jpegData,
                filename: "manual-\(UUID().uuidString).jpg",
                category: slotCategory ?? .other,
                source: .manualCamera,
                sharpnessScore: sharpness
            )
            capturedPhotos.append(photo)

            if let slotId {
                markSlotCaptured(slotId: slotId, photoId: photo.id)
            }

            aiState = .autoCaptured
            aiBannerText = "Photo saved: \((slotCategory ?? .other).displayName)"
            await persistAll()
        } catch {
            activeErrorMessage = error.localizedDescription
        }
    }

    func setPendingPreview(jpegData: Data, for slotId: String?) {
        pendingPreviewPhoto = PendingPhotoPreview(data: jpegData, slotId: slotId)
        postShotDecision = nil
    }

    func confirmPendingPhoto() async {
        guard let pending = pendingPreviewPhoto else { return }
        let sharpness = postShotDecision?.sharpness ?? 120.0
        postShotDecision = nil
        pendingPreviewPhoto = nil
        activeSlotForCamera = nil
        await captureManualPhoto(jpegData: pending.data, for: pending.slotId, sharpness: sharpness)
        completeStepFeedback(forSlotId: pending.slotId)
    }

    func discardPendingPhoto() {
        pendingPreviewPhoto = nil
        postShotDecision = nil
    }

    func deletePhoto(photoId: String) async {
        capturedPhotos.removeAll { $0.id == photoId }
        for zoneIndex in checklist.zones.indices {
            for slotIndex in checklist.zones[zoneIndex].slots.indices {
                checklist.zones[zoneIndex].slots[slotIndex].capturedPhotoIds.removeAll { $0 == photoId }
                if checklist.zones[zoneIndex].slots[slotIndex].capturedPhotoIds.isEmpty
                    && checklist.zones[zoneIndex].slots[slotIndex].status == .captured
                    && checklist.zones[zoneIndex].slots[slotIndex].kind == .photo {
                    checklist.zones[zoneIndex].slots[slotIndex].status = .pending
                }
            }
        }
        await persistAll()
    }

    func reassignPhoto(photoId: String, toSlotId slotId: String?) async {
        guard let photoIndex = capturedPhotos.firstIndex(where: { $0.id == photoId }) else { return }
        let oldSlotId = capturedPhotos[photoIndex].slotId
        capturedPhotos[photoIndex].slotId = slotId

        if let oldSlotId {
            updateSlot(id: oldSlotId) { slot in
                slot.capturedPhotoIds.removeAll { $0 == photoId }
                if slot.capturedPhotoIds.isEmpty && slot.status == .captured {
                    slot.status = .pending
                }
            }
        }
        if let slotId {
            let category = checklist.allSlots.first(where: { $0.id == slotId })?.targetCategory
            capturedPhotos[photoIndex].detectedCategory = category
            markSlotCaptured(slotId: slotId, photoId: photoId)
        }
        await persistAll()
    }

    func toggleAudioRecording(zoneId: String?, slotId: String?) async {
        if isRecordingAudio {
            audioPollingTask?.cancel()
            audioPollingTask = nil
            do {
                let recorded = try await audioRecorder.stopRecording(
                    visitId: visitId,
                    zoneId: zoneId ?? activeRecordingZoneId,
                    slotId: slotId
                )
                isRecordingAudio = false
                audioDurationSeconds = 0
                audioMeterLevel = 0
                activeRecordingZoneId = nil
                liveTranscriptText = nil
                hapticImpact(.light)

                let queued = try await offlineQueue.enqueueAudio(
                    visitId: visitId,
                    zoneId: recorded.zoneId,
                    slotId: recorded.slotId,
                    sourceURL: URL(fileURLWithPath: recorded.localFilePath),
                    durationSeconds: recorded.durationSeconds,
                    transcriptPreview: recorded.transcriptPreview
                )
                audioNotes.append(queued)
                await persistAll()

                if isOfflineProvider() {
                    audioTranscriptionNotice = "Voice note saved on this phone. It sends when you\u{2019}re online."
                } else {
                    await transcribeSavedAudioNote(queued)
                }
            } catch {
                isRecordingAudio = false
                activeRecordingZoneId = nil
                liveTranscriptText = nil
                activeErrorMessage = error.localizedDescription
            }
        } else {
            do {
                stopSpeech()
                hapticImpact(.medium)
                audioTranscriptionNotice = nil
                lastTalkReadBack = nil
                liveTranscriptText = "Listening\u{2026}"
                _ = try await audioRecorder.startRecording(visitId: visitId)
                isRecordingAudio = true
                activeRecordingZoneId = zoneId
                audioDurationSeconds = 0
                audioMeterLevel = 0.2

                audioPollingTask?.cancel()
                audioPollingTask = Task { [weak self] in
                    while !Task.isCancelled {
                        try? await Task.sleep(for: .milliseconds(100))
                        guard let self, self.isRecordingAudio else { break }
                        self.audioDurationSeconds = self.audioRecorder.elapsedSeconds
                        self.audioMeterLevel = self.audioRecorder.meterLevel
                    }
                }
            } catch {
                activeErrorMessage = error.localizedDescription
            }
        }
    }

    func updateChoice(slotId: String, choice: String) async {
        stopSpeech()
        updateSlot(id: slotId) { slot in
            slot.selectedChoice = choice
            slot.skipReason = nil
            slot.status = .captured
        }
        await persistAll()
        completeStepFeedback(forSlotId: slotId)
    }

    func updateNumber(slotId: String, value: Double?) async {
        updateSlot(id: slotId) { slot in
            slot.numericAnswer = value
            slot.skipReason = nil
            slot.status = value == nil ? .pending : .captured
        }
        await persistAll()
    }

    func updateText(slotId: String, text: String) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        updateSlot(id: slotId) { slot in
            slot.textAnswer = text
            slot.skipReason = nil
            slot.status = trimmed.isEmpty ? .pending : .captured
        }
        await persistAll()
    }

    func skipSlot(slotId: String, reason: String) async {
        stopSpeech()
        updateSlot(id: slotId) { slot in
            slot.status = .skipped
            slot.skipReason = reason
        }
        if focusedSlotId == slotId {
            focusedSlotId = nil
        }
        await persistAll()
    }

    func addQuickTextNote(_ text: String, zoneId: String?) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }

        if let freetextSlot = checklist.allSlots.first(where: {
            $0.kind == .freetext && (zoneId == nil || $0.zoneId == zoneId)
        }) {
            let combined = [freetextSlot.textAnswer, trimmed]
                .compactMap { $0?.trimmingCharacters(in: .whitespacesAndNewlines) }
                .filter { !$0.isEmpty }
                .joined(separator: "\n")
            await updateText(slotId: freetextSlot.id, text: combined)
        } else {
            draftFacts.append(
                OnDeviceDraftFact(
                    key: "visit.quick_note",
                    value: trimmed,
                    confidence: 1.0,
                    isValidated: false
                )
            )
            await persistAll()
        }
    }

    func dismissAlertBanner() {
        activeAlertMessage = nil
    }

    func handleAppDidEnterBackground() async {
        if isRecordingAudio {
            await stopRecordingForInterruption(
                notice: "Recording stopped. Voice note saved on this phone."
            )
        }
        await persistAll()
        stopCameraPipeline()
    }

    func handleAppDidBecomeActive() async {
        await loadPersistedSession()
        // The camera runs only while the guided camera is on screen.
        if isCameraPresented {
            await startCameraPipeline()
            syncCoordinatorAutoSnap()
        }
    }

    func handleAudioSessionInterruption(type: AVAudioSession.InterruptionType) async {
        switch type {
        case .began:
            if isRecordingAudio {
                await stopRecordingForInterruption(
                    notice: "Recording was interrupted. Voice note saved on this phone."
                )
            }
        case .ended:
            await loadPersistedSession()
        @unknown default:
            break
        }
    }

    private func stopRecordingForInterruption(notice: String) async {
        audioPollingTask?.cancel()
        audioPollingTask = nil
        do {
            let recorded = try await audioRecorder.stopRecording(
                visitId: visitId,
                zoneId: activeRecordingZoneId,
                slotId: nil
            )
            isRecordingAudio = false
            audioDurationSeconds = 0
            audioMeterLevel = 0
            activeRecordingZoneId = nil

            let queued = try await offlineQueue.enqueueAudio(
                visitId: visitId,
                zoneId: recorded.zoneId,
                slotId: recorded.slotId,
                sourceURL: URL(fileURLWithPath: recorded.localFilePath),
                durationSeconds: recorded.durationSeconds,
                transcriptPreview: recorded.transcriptPreview
            )
            audioNotes.append(queued)
            audioTranscriptionNotice = notice
            await persistAll()
        } catch {
            isRecordingAudio = false
            audioDurationSeconds = 0
            audioMeterLevel = 0
            activeRecordingZoneId = nil
            await persistAll()
        }
    }

    // MARK: - Private Helpers

    private func transcribeSavedAudioNote(_ note: AudioNote) async {
        isTranscribingAudio = true
        audioTranscriptionNotice = nil
        defer { isTranscribingAudio = false }

        do {
            let result = try await voiceTranscriptionServiceProvider().transcribe(
                wavURL: note.resolvedFileURL,
                language: voiceLanguageProvider().rawValue,
                speaker: "consultant"
            )
            if let index = audioNotes.firstIndex(where: { $0.id == note.id }) {
                let trimmedText = result.text.trimmingCharacters(in: .whitespacesAndNewlines)
                audioNotes[index].transcriptPreview = trimmedText.isEmpty ? nil : trimmedText
                audioNotes[index].transcriptSegments = result.segments
                if let readBack = TalkFeedbackFormatter.readBackLine(for: trimmedText) {
                    lastTalkReadBack = readBack
                    speakTransition(readBack)
                } else {
                    lastTalkReadBack = nil
                    audioTranscriptionNotice = TalkFeedbackFormatter.recoveryMessage
                    speakTransition(TalkFeedbackFormatter.recoveryMessage)
                }
                await persistAll()
            }
        } catch {
            // Local-first safety: keep the WAV recording saved offline and show a non-blocking recovery prompt.
            lastTalkReadBack = nil
            audioTranscriptionNotice = TalkFeedbackFormatter.recoveryMessage
            speakTransition(TalkFeedbackFormatter.recoveryMessage)
        }
    }

    private func wireHardwareCallbacks() {
        audioRecorder.onSpeechStarted = { [weak self] timestamp in
            self?._cameraService.notifySpeechStarted(at: timestamp)
        }

        _cameraService.onFrameArrived = { [coordinator] timestamp in
            coordinator.noteFrameArrived(at: timestamp)
        }

        _cameraService.onEvaluatedFrame = { [coordinator] packet in
            coordinator.ingestEvaluatedFrame(
                jpegData: packet.jpegData,
                sharpness: packet.sharpness,
                motion: packet.motion,
                at: packet.timestamp
            )
        }

        _cameraService.onInterruptionChanged = { [weak self] interrupted in
            guard let self else { return }
            if interrupted {
                self.aiState = .cameraLost
                self.aiBannerText = "Camera stopped. Tap to try again."
            } else {
                self.aiState = .scanning
                self.aiBannerText = "Camera ready. Point it at the equipment."
            }
        }

        coordinator.onEvent = { [weak self] event in
            Task { @MainActor [weak self] in
                guard let self else { return }
                await self.handleCoordinatorEvent(event)
            }
        }
    }

    private func handleCoordinatorEvent(_ event: AutoCaptureEvent) async {
        switch event {
        case .coachStateChanged(let state, let phrase):
            switch state {
            case .aiming, .idle:
                aiState = .scanning
                aiBannerText = phrase ?? "Point the camera at the meter cabinet, heat pump, or roof"
            case .holdStill:
                aiState = .holdStill
                aiBannerText = "Hold still. Focusing."
            case .sharp:
                aiState = .sharp
                aiBannerText = "Clear view. Checking the photo\u{2026}"
            case .saved:
                aiState = .sharp
                aiBannerText = "Steady. Checking the photo\u{2026}"
            case .cameraLost:
                aiState = .cameraLost
                aiBannerText = "Camera stopped. Tap to try again."
            }
        case .debugStatus(let line):
            debugStatusLine = line
        case .captured(let jpegData, let slotId, let subjectLabel, let category, let sharpness, let facts):
            // Only a visible camera may take photos, and only one at a time: the photo waits for "Use photo".
            guard isCameraPresented, cameraReview == nil, !isSavingCameraReview, autoSnapEnabled else {
                debugStatusLine = "auto photo ignored (camera not ready)"
                return
            }
            stageCameraReview(
                jpegData: jpegData,
                slotId: slotId,
                origin: .auto,
                category: category,
                subjectLabel: subjectLabel,
                sharpness: sharpness,
                facts: facts
            )
        case .triggerAlert(let alert):
            aiState = .triggerAlert
            activeAlertMessage = alert.message
            aiBannerText = alert.message
        }
    }

    private func markSlotCaptured(slotId: String, photoId: String) {
        updateSlot(id: slotId) { slot in
            if !slot.capturedPhotoIds.contains(photoId) {
                slot.capturedPhotoIds.append(photoId)
            }
            slot.skipReason = nil
            slot.status = .captured
        }
    }

    private func updateSlot(id: String, mutate: (inout ChecklistSlot) -> Void) {
        for zoneIndex in checklist.zones.indices {
            if let slotIndex = checklist.zones[zoneIndex].slots.firstIndex(where: { $0.id == id }) {
                mutate(&checklist.zones[zoneIndex].slots[slotIndex])
                coordinator.updateChecklist(checklist)
                return
            }
        }
    }

    private func persistAll() async {
        coordinator.updateChecklist(checklist)
        try? await checklistService.saveChecklist(checklist)
        let snapshot = AuditSessionSnapshot(
            visitId: visitId,
            capturedPhotos: capturedPhotos,
            audioNotes: audioNotes,
            draftFacts: draftFacts
        )
        try? await offlineQueue.saveSessionSnapshot(snapshot)
    }
}
