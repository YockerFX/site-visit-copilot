import AudioToolbox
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
    static let maxAudioChunkSeconds: TimeInterval = 60.0 // ~2.88 MiB WAV per chunk so stacked uploads stay fast and reliable

    let visitId: String
    var mode: CaptureMode
    var autoSnapEnabled: Bool
    private(set) var checklist: AuditChecklist
    private(set) var capturedPhotos: [CapturedPhoto] = []
    private(set) var audioNotes: [AudioNote] = []
    private(set) var draftFacts: [OnDeviceDraftFact] = []
    private(set) var activeAlertMessage: String?
    private(set) var aiBannerText: String = "Take photos while talking — backend Gemini verifies all details"
    private(set) var aiState: CaptureCoachUIState = .scanning
    private(set) var debugStatusLine: String = ""
    private(set) var isRecordingAudio = false
    private(set) var isTranscribingAudio = false
    private(set) var audioTranscriptionNotice: String?
    private(set) var audioDurationSeconds: TimeInterval = 0
    private(set) var totalWalkthroughAudioSeconds: TimeInterval = 0
    private(set) var audioMeterLevel: Float = 0
    private(set) var activeRecordingZoneId: String?
    private(set) var isTorchEnabled = false
    private(set) var cameraAuthorizationDenied = false
    private(set) var activeErrorMessage: String?

    var activeSlotForCamera: ChecklistSlot?
    /// True only while the guided camera is on screen. Auto-snap for a step is allowed only then.
    private(set) var isGuidedCameraPresented = false
    /// A taken photo waiting for "Use photo" or "Retake photo". Not saved yet.
    private(set) var cameraReview: CameraReview?
    /// Counts taken photos so the camera view can flash once per photo.
    private(set) var cameraCaptureCount = 0
    private(set) var isSavingCameraReview = false
    var pendingPreviewPhoto: PendingPhotoPreview?
    var inspectingPhoto: CapturedPhoto?
    var inspectingAudioNote: AudioNote?
    var inspectingSlot: ChecklistSlot?
    var skipTargetSlot: ChecklistSlot?

    var isLocalVisionActive: Bool {
        localVisionEnabledProvider()
    }

    var canSubmit: Bool {
        !capturedPhotos.isEmpty || !audioNotes.isEmpty || isRecordingAudio || checklist.completedAnyCount > 0
    }

    var cameraService: CameraService { _cameraService }

    /// Automatic photos need the on-device engine switched on and ready, plus camera access. Otherwise the camera is manual only.
    var isAutoSnapAvailable: Bool {
        localVisionEnabledProvider() && visionService.isReady && !cameraAuthorizationDenied
    }

    var cameraStatusErrorMessage: String? { activeErrorMessage }

    private let checklistService: ChecklistService
    private let offlineQueue: OfflineQueueService
    private let _cameraService: CameraService
    private let audioRecorder: AudioRecorderService
    private let coordinator: AutoCaptureCoordinator
    private let visionService: OnDeviceVisionService
    private let auditSyncServiceProvider: () -> AuditSyncService?
    private let localVisionEnabledProvider: () -> Bool
    private let voiceTranscriptionServiceProvider: () -> VoiceTranscriptionService
    private let voiceLanguageProvider: () -> VoiceLanguage
    private let isOfflineProvider: () -> Bool

    private var coachTickTask: Task<Void, Never>?
    private var audioPollingTask: Task<Void, Never>?
    private var isRotatingChunk = false
    private var slotCaptureAttempts: [String: Int] = [:]

    init(
        visitId: String,
        initialMode: CaptureMode = .auto,
        checklist: AuditChecklist,
        checklistService: ChecklistService,
        offlineQueue: OfflineQueueService,
        cameraService: CameraService,
        audioRecorder: AudioRecorderService,
        visionService: OnDeviceVisionService,
        auditSyncServiceProvider: @escaping () -> AuditSyncService? = { nil },
        localVisionEnabledProvider: @escaping () -> Bool = { false },
        voiceTranscriptionServiceProvider: @escaping () -> VoiceTranscriptionService = { MockVoiceTranscriptionService() },
        voiceLanguageProvider: @escaping () -> VoiceLanguage = { .de },
        isOfflineProvider: @escaping () -> Bool = { false },
        seedFacts: [String: String] = [:]
    ) {
        self.visitId = visitId
        self.mode = initialMode
        self.checklist = checklist
        self.checklistService = checklistService
        self.offlineQueue = offlineQueue
        self._cameraService = cameraService
        self.audioRecorder = audioRecorder
        self.visionService = visionService
        self.auditSyncServiceProvider = auditSyncServiceProvider
        self.localVisionEnabledProvider = localVisionEnabledProvider
        self.voiceTranscriptionServiceProvider = voiceTranscriptionServiceProvider
        self.voiceLanguageProvider = voiceLanguageProvider
        self.isOfflineProvider = isOfflineProvider
        self.autoSnapEnabled = localVisionEnabledProvider()
        self.coordinator = AutoCaptureCoordinator(
            checklist: checklist,
            visionService: visionService,
            seedFacts: seedFacts
        )
        self.coordinator.setAutoSnapEnabled(self.autoSnapEnabled)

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
            totalWalkthroughAudioSeconds = audioNotes.reduce(0) { $0 + $1.durationSeconds }
        }
    }

    func applyRefreshedChecklist(_ updated: AuditChecklist) {
        checklist = updated
        coordinator.updateChecklist(updated)
    }

    func startCameraPipeline() async {
        let localEnabled = localVisionEnabledProvider()
        autoSnapEnabled = localEnabled
        syncCoordinatorAutoSnap()
        if let liveCam = _cameraService as? LiveCameraService {
            liveCam.setFrameAnalysisEnabled(localEnabled)
        }

        await _cameraService.start()
        cameraAuthorizationDenied = _cameraService.authorizationDenied
        isTorchEnabled = _cameraService.isTorchEnabled

        if localEnabled {
            if visionService.isReady {
                let service = visionService
                Task.detached(priority: .utility) {
                    try? await service.prepare()
                }
            }
            coordinator.start(at: ProcessInfo.processInfo.systemUptime)
            coachTickTask?.cancel()
            coachTickTask = Task { [weak self] in
                while !Task.isCancelled {
                    try? await Task.sleep(for: .seconds(1))
                    guard let self else { break }
                    self.coordinator.tick(at: ProcessInfo.processInfo.systemUptime)
                }
            }
        } else {
            coachTickTask?.cancel()
            coachTickTask = nil
            aiState = .scanning
            aiBannerText = "Walkthrough ready — snap photos while speaking"
        }
    }

    func stopCameraPipeline() {
        coachTickTask?.cancel()
        coachTickTask = nil
        coordinator.stop(at: ProcessInfo.processInfo.systemUptime)
        if let liveCam = _cameraService as? LiveCameraService {
            liveCam.setFrameAnalysisEnabled(false)
        }
        _cameraService.stop()
        isTorchEnabled = false
    }

    func switchMode(to newMode: CaptureMode) {
        guard mode != newMode else { return }
        mode = newMode
        syncCoordinatorAutoSnap()
        if newMode == .manual {
            // Stop camera & local AI immediately in Checklist mode so battery/CPU stay quiet.
            stopCameraPipeline()
        } else {
            Task { [weak self] in
                await self?.startCameraPipeline()
            }
        }
    }

    /// Starts continuous walkthrough audio automatically if not already recording.
    func startContinuousWalkthroughAudioIfNeeded() async {
        guard !isRecordingAudio else { return }
        await toggleAudioRecording(zoneId: nil, slotId: nil)
    }

    /// Finalizes active walkthrough recording and stops camera before backend submission or exit.
    func finalizeBeforeSubmit() async {
        DebugLog.log("Session", "finalizeBeforeSubmit start isRecordingAudio=\(isRecordingAudio)")
        if isRecordingAudio {
            await stopAndPersistActiveAudio(transcribeImmediately: false)
            DebugLog.log("Session", "stopAndPersistActiveAudio done")
        }
        stopCameraPipeline()
        DebugLog.log("Session", "stopCameraPipeline done")
        await persistAll()
        DebugLog.log("Session", "persistAll done")
    }

    func toggleTorch() {
        let next = !isTorchEnabled
        _cameraService.setTorch(enabled: next)
        isTorchEnabled = next
    }

    func toggleAutoSnap() {
        guard localVisionEnabledProvider() else {
            autoSnapEnabled = false
            return
        }
        autoSnapEnabled.toggle()
        syncCoordinatorAutoSnap()
        if let liveCam = _cameraService as? LiveCameraService {
            liveCam.setFrameAnalysisEnabled(autoSnapEnabled)
        }
        if !autoSnapEnabled {
            aiBannerText = "Auto-snap paused — tap shutter to capture"
            aiState = .scanning
        } else {
            aiBannerText = "On-device framing assist active"
            aiState = .scanning
        }
    }

    /// The coordinator may snap only while a camera is visible, nothing waits for review and nothing is saving.
    /// The walkthrough camera counts as visible while the session is in walkthrough mode.
    private func syncCoordinatorAutoSnap() {
        let allowed = autoSnapEnabled
            && localVisionEnabledProvider()
            && cameraReview == nil
            && !isSavingCameraReview
            && (isGuidedCameraPresented || mode == .auto)
        coordinator.setAutoSnapEnabled(allowed)
    }

    // MARK: - Guided camera (one photo step)

    func cameraDidAppear() async {
        isGuidedCameraPresented = true
        cameraReview = nil
        activeErrorMessage = nil
        aiState = .scanning
        syncCoordinatorAutoSnap()
        await startCameraPipeline()
        // Closed while the camera was still starting: do not leave it running.
        if !isGuidedCameraPresented {
            if mode == .manual { stopCameraPipeline() }
            return
        }
        syncCoordinatorAutoSnap()
    }

    func cameraDidClose() {
        isGuidedCameraPresented = false
        cameraReview = nil
        activeErrorMessage = nil
        syncCoordinatorAutoSnap()
        // A walkthrough underneath keeps its own camera running.
        if mode == .manual {
            stopCameraPipeline()
        }
    }

    func retryCameraAfterFailure() async {
        activeErrorMessage = nil
        aiState = .scanning
        await startCameraPipeline()
        syncCoordinatorAutoSnap()
    }

    /// Manual shutter: takes the photo and shows it for review. Nothing is saved until "Use photo".
    func captureForReview(slotId: String?) async {
        guard isGuidedCameraPresented, cameraReview == nil, !isSavingCameraReview else { return }
        activeErrorMessage = nil
        do {
            let jpegData = try await _cameraService.captureStillPhoto()
            guard isGuidedCameraPresented, cameraReview == nil else { return }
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

    #if DEBUG
    /// Simulator and tests: stands in for the coordinator's capture event so the review flow works without a camera.
    func simulateAutoSnapForReview(slot: ChecklistSlot?) {
        guard isGuidedCameraPresented, cameraReview == nil, !isSavingCameraReview else { return }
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
    #endif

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
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        if !decision.passed {
            UINotificationFeedbackGenerator().notificationOccurred(.warning)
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
        switch review.origin {
        case .manual:
            await captureManualPhoto(jpegData: review.jpegData, for: review.slotId, sharpness: review.decision.sharpness)
        case .auto:
            await handleAutoCapturedPhoto(
                jpegData: review.jpegData,
                slotId: review.slotId,
                subjectLabel: review.subjectLabel,
                category: review.category ?? .other,
                sharpness: review.sharpness,
                facts: review.facts
            )
        }
        return true
    }

    func retakeFromCameraReview() {
        guard let review = cameraReview else { return }
        if review.passedQuality {
            slotCaptureAttempts[review.slotId ?? "_unassigned"] = 0
        }
        cameraReview = nil
        aiState = .scanning
        if localVisionEnabledProvider() {
            coordinator.start(at: ProcessInfo.processInfo.systemUptime)
        }
        syncCoordinatorAutoSnap()
    }

    func triggerManualShutter(slotId: String? = nil) async {
        do {
            let jpegData = try await _cameraService.captureStillPhoto()
            playShutterSound()
            if let slotId {
                pendingPreviewPhoto = PendingPhotoPreview(data: jpegData, slotId: slotId)
            } else {
                await captureManualPhoto(jpegData: jpegData, for: nil)
            }
        } catch {
            activeErrorMessage = error.localizedDescription
        }
    }

    func captureIntoSlot(slotId: String) async -> Bool {
        do {
            let jpegData = try await _cameraService.captureStillPhoto()
            playShutterSound()
            await captureManualPhoto(jpegData: jpegData, for: slotId)
            return activeErrorMessage == nil
        } catch {
            activeErrorMessage = error.localizedDescription
            return false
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
            let trimmedTag = subjectLabel?.trimmingCharacters(in: .whitespacesAndNewlines)
            let resolvedTag = (trimmedTag?.isEmpty == false) ? trimmedTag : nil
            var photo = try await offlineQueue.enqueuePhoto(
                visitId: visitId,
                slotId: matchingSlotId,
                jpegData: jpegData,
                filename: "auto-\(category.rawValue)-\(UUID().uuidString).jpg",
                category: category == .other ? nil : category,
                source: .autoAI,
                sharpnessScore: sharpness
            )
            photo.dynamicLabel = resolvedTag
            photo.description = resolvedTag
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
            if let bannerLabel = resolvedTag ?? (category != .other ? category.displayName : nil) {
                aiBannerText = "Saved: \(bannerLabel)"
            } else {
                aiBannerText = "Photo saved"
            }
            playShutterSound()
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
                category: slotCategory,
                source: .manualCamera,
                sharpnessScore: sharpness
            )
            capturedPhotos.append(photo)

            if let slotId {
                markSlotCaptured(slotId: slotId, photoId: photo.id)
            }

            aiState = .autoCaptured
            aiBannerText = "Photo saved"
            UINotificationFeedbackGenerator().notificationOccurred(.success)
            await persistAll()
        } catch {
            activeErrorMessage = error.localizedDescription
        }
    }

    func setPendingPreview(jpegData: Data, for slotId: String?) {
        pendingPreviewPhoto = PendingPhotoPreview(data: jpegData, slotId: slotId)
    }

    func confirmPendingPhoto() async {
        guard let pending = pendingPreviewPhoto else { return }
        pendingPreviewPhoto = nil
        activeSlotForCamera = nil
        await captureManualPhoto(jpegData: pending.data, for: pending.slotId)
    }

    func discardPendingPhoto() {
        pendingPreviewPhoto = nil
    }

    private func playShutterSound() {
        // System shutter sound (1108) plays without touching AVAudioSession, keeping walkthrough recording intact.
        AudioServicesPlaySystemSound(1108)
    }

    func deletePhoto(photoId: String) async {
        capturedPhotos.removeAll { $0.id == photoId }
        for zoneIndex in checklist.zones.indices {
            for slotIndex in checklist.zones[zoneIndex].slots.indices {
                checklist.zones[zoneIndex].slots[slotIndex].capturedPhotoIds.removeAll { $0 == photoId }
                if checklist.zones[zoneIndex].slots[slotIndex].capturedPhotoIds.isEmpty
                    && checklist.zones[zoneIndex].slots[slotIndex].remoteAttachmentIds.isEmpty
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
                if slot.capturedPhotoIds.isEmpty && slot.remoteAttachmentIds.isEmpty && slot.status == .captured {
                    slot.status = .pending
                }
            }
        }
        if let slotId {
            let category = checklist.allSlots.first(where: { $0.id == slotId })?.targetCategory
            capturedPhotos[photoIndex].detectedCategory = category
            markSlotCaptured(slotId: slotId, photoId: photoId)
        } else {
            capturedPhotos[photoIndex].detectedCategory = nil
        }
        await persistAll()
    }

    func updatePhotoDescription(photoId: String, description: String?) async {
        guard let photoIndex = capturedPhotos.firstIndex(where: { $0.id == photoId }) else { return }
        let trimmed = description?.trimmingCharacters(in: .whitespacesAndNewlines)
        let normalized = (trimmed?.isEmpty == false) ? trimmed : nil
        capturedPhotos[photoIndex].description = normalized
        capturedPhotos[photoIndex].dynamicLabel = normalized
        await persistAll()
    }

    func deleteAudioNote(noteId: String) async {
        if let existing = audioNotes.first(where: { $0.id == noteId }) {
            try? FileManager.default.removeItem(at: existing.resolvedFileURL)
        }
        audioNotes.removeAll { $0.id == noteId }
        totalWalkthroughAudioSeconds = audioNotes.reduce(0) { $0 + $1.durationSeconds }
        if inspectingAudioNote?.id == noteId {
            inspectingAudioNote = nil
        }
        await persistAll()
    }

    func updateAudioNoteTranscript(noteId: String, transcript: String?) async {
        guard let index = audioNotes.firstIndex(where: { $0.id == noteId }) else { return }
        let trimmed = transcript?.trimmingCharacters(in: .whitespacesAndNewlines)
        audioNotes[index].transcriptPreview = (trimmed?.isEmpty == false) ? trimmed : nil
        await persistAll()
    }

    func toggleAudioRecording(zoneId: String?, slotId: String?) async {
        if isRecordingAudio {
            await stopAndPersistActiveAudio(
                zoneId: zoneId ?? activeRecordingZoneId,
                slotId: slotId,
                transcribeImmediately: mode == .manual
            )
        } else {
            await startAudioChunk(zoneId: zoneId)
        }
    }

    private func startAudioChunk(zoneId: String?) async {
        do {
            audioTranscriptionNotice = nil
            _ = try await audioRecorder.startRecording(visitId: visitId)
            isRecordingAudio = true
            activeRecordingZoneId = zoneId
            audioDurationSeconds = 0
            audioMeterLevel = 0.2

            audioPollingTask?.cancel()
            audioPollingTask = Task { [weak self] in
                while !Task.isCancelled {
                    try? await Task.sleep(for: .milliseconds(150))
                    guard let self, self.isRecordingAudio else { break }
                    self.audioDurationSeconds = self.audioRecorder.elapsedSeconds
                    self.audioMeterLevel = self.audioRecorder.meterLevel

                    // Auto-rotate WAV chunk before approaching backend 15 MiB cap (~3 min @ 24 kHz mono PCM16).
                    if self.audioDurationSeconds >= Self.maxAudioChunkSeconds && !self.isRotatingChunk {
                        self.isRotatingChunk = true
                        let currentZone = self.activeRecordingZoneId
                        await self.stopAndPersistActiveAudio(
                            zoneId: currentZone,
                            slotId: nil,
                            transcribeImmediately: false
                        )
                        await self.startAudioChunk(zoneId: currentZone)
                        self.isRotatingChunk = false
                        break
                    }
                }
            }
        } catch {
            activeErrorMessage = error.localizedDescription
        }
    }

    private func stopAndPersistActiveAudio(
        zoneId: String? = nil,
        slotId: String? = nil,
        transcribeImmediately: Bool
    ) async {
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

            let queued = try await offlineQueue.enqueueAudio(
                visitId: visitId,
                zoneId: recorded.zoneId,
                slotId: recorded.slotId,
                sourceURL: URL(fileURLWithPath: recorded.localFilePath),
                durationSeconds: recorded.durationSeconds,
                transcriptPreview: recorded.transcriptPreview
            )
            audioNotes.append(queued)
            totalWalkthroughAudioSeconds = audioNotes.reduce(0) { $0 + $1.durationSeconds }
            await persistAll()

            if transcribeImmediately {
                if isOfflineProvider() {
                    audioTranscriptionNotice = "Offline — recording saved locally for sync."
                } else {
                    await transcribeSavedAudioNote(queued)
                }
            }
        } catch {
            isRecordingAudio = false
            activeRecordingZoneId = nil
            activeErrorMessage = error.localizedDescription
        }
    }

    func updateChoice(slotId: String, choice: String) async {
        var updatedSlot: ChecklistSlot?
        updateSlot(id: slotId) { slot in
            slot.selectedChoice = choice
            slot.skipReason = nil
            slot.status = .verified
            slot.lockedByUser = true
            updatedSlot = slot
        }
        await persistAll()
        if let slot = updatedSlot, !isOfflineProvider() {
            await syncSlotPatchToBackend(slot: slot, choice: choice, textValue: nil, markNotApplicable: false)
        }
    }

    func updateNumber(slotId: String, value: Double?) async {
        var updatedSlot: ChecklistSlot?
        updateSlot(id: slotId) { slot in
            slot.numericAnswer = value
            slot.skipReason = nil
            slot.status = value == nil ? .pending : .captured
            slot.lockedByUser = value != nil
            updatedSlot = slot
        }
        await persistAll()
        if let slot = updatedSlot, let value, !isOfflineProvider() {
            await syncSlotPatchToBackend(slot: slot, choice: nil, textValue: String(value), markNotApplicable: false)
        }
    }

    func updateText(slotId: String, text: String) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        var updatedSlot: ChecklistSlot?
        updateSlot(id: slotId) { slot in
            slot.textAnswer = text
            slot.skipReason = nil
            slot.status = trimmed.isEmpty ? .pending : .verified
            slot.lockedByUser = !trimmed.isEmpty
            updatedSlot = slot
        }
        await persistAll()
        if let slot = updatedSlot, !trimmed.isEmpty, !isOfflineProvider() {
            await syncSlotPatchToBackend(slot: slot, choice: nil, textValue: trimmed, markNotApplicable: false)
        }
    }

    func skipSlot(slotId: String, reason: String) async {
        var updatedSlot: ChecklistSlot?
        updateSlot(id: slotId) { slot in
            slot.status = .skipped
            slot.skipReason = reason
            updatedSlot = slot
        }
        await persistAll()
        if let slot = updatedSlot, !isOfflineProvider() {
            await syncSlotPatchToBackend(slot: slot, choice: nil, textValue: nil, markNotApplicable: true)
        }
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

    func clearError() {
        activeErrorMessage = nil
    }

    // MARK: - Private Helpers

    private func syncSlotPatchToBackend(
        slot: ChecklistSlot,
        choice: String?,
        textValue: String?,
        markNotApplicable: Bool
    ) async {
        guard let syncService = auditSyncServiceProvider() else { return }
        do {
            try await syncService.patchChecklistItem(
                visitId: visitId,
                slot: slot,
                choice: choice,
                textValue: textValue,
                markNotApplicable: markNotApplicable
            )
        } catch {
            // Keep local edit saved; surfaced non-destructively so consultant is never blocked.
            activeErrorMessage = "Saved on device (sync pending: \(error.localizedDescription))"
        }
    }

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
                await persistAll()
            }
        } catch {
            audioTranscriptionNotice = "Saved locally; will transcribe on submit."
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
                self.aiBannerText = "Camera paused — tap to retry"
            } else {
                self.aiState = .scanning
                self.aiBannerText = "Camera ready"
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
        guard localVisionEnabledProvider() else { return }
        switch event {
        case .coachStateChanged(let state, let phrase):
            switch state {
            case .aiming, .idle:
                aiState = .scanning
                aiBannerText = phrase ?? "On-device framing assist active"
            case .holdStill:
                aiState = .holdStill
                aiBannerText = "Hold steady..."
            case .sharp:
                aiState = .sharp
                aiBannerText = "Clear frame detected"
            case .saved:
                aiState = .sharp
                aiBannerText = "Checking frame..."
            case .cameraLost:
                aiState = .cameraLost
                aiBannerText = "Camera interrupted"
            }
        case .debugStatus(let line):
            debugStatusLine = line
        case .captured(let jpegData, let slotId, let subjectLabel, let category, let sharpness, let facts):
            if isGuidedCameraPresented {
                // A photo step: one photo at a time, and it waits for "Use photo".
                guard cameraReview == nil, !isSavingCameraReview, autoSnapEnabled else {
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
            } else if mode == .auto {
                // Walkthrough keeps saving straight away.
                await handleAutoCapturedPhoto(
                    jpegData: jpegData,
                    slotId: slotId,
                    subjectLabel: subjectLabel,
                    category: category,
                    sharpness: sharpness,
                    facts: facts
                )
            } else {
                debugStatusLine = "auto photo ignored (camera not on screen)"
            }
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
        do {
            try await checklistService.saveChecklist(checklist)
            let snapshot = AuditSessionSnapshot(
                visitId: visitId,
                capturedPhotos: capturedPhotos,
                audioNotes: audioNotes,
                draftFacts: draftFacts
            )
            try await offlineQueue.saveSessionSnapshot(snapshot)
        } catch {
            activeErrorMessage = "Local save error: \(error.localizedDescription)"
        }
    }
}
