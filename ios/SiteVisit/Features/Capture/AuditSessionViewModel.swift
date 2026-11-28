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
    private(set) var aiBannerText: String = "Scanning — point at meter cabinet, heat pump, or roof"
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

    var activeSlotForCamera: ChecklistSlot?
    var pendingPreviewPhoto: PendingPhotoPreview?
    var inspectingPhoto: CapturedPhoto?
    var skipTargetSlot: ChecklistSlot?

    var canSubmit: Bool {
        !capturedPhotos.isEmpty || !audioNotes.isEmpty || checklist.completedAnyCount > 0
    }

    var cameraService: CameraService { _cameraService }

    private let checklistService: ChecklistService
    private let offlineQueue: OfflineQueueService
    private let _cameraService: CameraService
    private let audioRecorder: AudioRecorderService
    private let coordinator: AutoCaptureCoordinator
    private let voiceTranscriptionServiceProvider: () -> VoiceTranscriptionService
    private let voiceLanguageProvider: () -> VoiceLanguage
    private let isOfflineProvider: () -> Bool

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
        seedFacts: [String: String] = [:]
    ) {
        self.visitId = visitId
        self.mode = initialMode
        self.checklist = checklist
        self.checklistService = checklistService
        self.offlineQueue = offlineQueue
        self._cameraService = cameraService
        self.audioRecorder = audioRecorder
        self.voiceTranscriptionServiceProvider = voiceTranscriptionServiceProvider
        self.voiceLanguageProvider = voiceLanguageProvider
        self.isOfflineProvider = isOfflineProvider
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
        coordinator.setAutoSnapEnabled(autoSnapEnabled)
        if !autoSnapEnabled {
            aiBannerText = "AI Auto-Snap paused — tap shutter to capture"
            aiState = .scanning
        } else {
            aiBannerText = "Scanning — point at meter cabinet, heat pump, or roof"
            aiState = .scanning
        }
    }

    func triggerManualShutter(slotId: String? = nil) async {
        do {
            let jpegData = try await _cameraService.captureStillPhoto()
            if let slotId {
                pendingPreviewPhoto = PendingPhotoPreview(data: jpegData, slotId: slotId)
            } else {
                await captureManualPhoto(jpegData: jpegData, for: nil)
            }
        } catch {
            activeErrorMessage = error.localizedDescription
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
            aiBannerText = "Saved: \(subjectLabel ?? category.displayName)"
            UINotificationFeedbackGenerator().notificationOccurred(.success)

            await persistAll()
        } catch {
            activeErrorMessage = error.localizedDescription
        }
    }

    func captureManualPhoto(jpegData: Data, for slotId: String?) async {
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
                sharpnessScore: 120.0
            )
            capturedPhotos.append(photo)

            if let slotId {
                markSlotCaptured(slotId: slotId, photoId: photo.id)
            }

            aiState = .autoCaptured
            aiBannerText = "Saved: \((slotCategory ?? .other).displayName)"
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
                    audioTranscriptionNotice = "Offline mode — WAV note saved locally for sync."
                } else {
                    await transcribeSavedAudioNote(queued)
                }
            } catch {
                isRecordingAudio = false
                activeRecordingZoneId = nil
                activeErrorMessage = error.localizedDescription
            }
        } else {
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
        updateSlot(id: slotId) { slot in
            slot.selectedChoice = choice
            slot.skipReason = nil
            slot.status = .captured
        }
        await persistAll()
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
        updateSlot(id: slotId) { slot in
            slot.status = .skipped
            slot.skipReason = reason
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
                notice: "Recording stopped in background — WAV note saved locally."
            )
        }
        await persistAll()
        stopCameraPipeline()
    }

    func handleAppDidBecomeActive() async {
        await loadPersistedSession()
        await startCameraPipeline()
    }

    func handleAudioSessionInterruption(type: AVAudioSession.InterruptionType) async {
        switch type {
        case .began:
            if isRecordingAudio {
                await stopRecordingForInterruption(
                    notice: "Recording interrupted by phone call or system audio — WAV note saved locally."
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
                await persistAll()
            }
        } catch {
            // Local-first safety: keep the WAV recording saved offline and show a non-blocking notice.
            audioTranscriptionNotice = "Saved locally; transcription skipped (\(error.localizedDescription))"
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
                self.aiBannerText = "Camera feed interrupted — tap to retry"
            } else {
                self.aiState = .scanning
                self.aiBannerText = "Camera ready — scanning for site equipment"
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
                aiBannerText = phrase ?? "Scanning — point at meter cabinet, heat pump, or roof"
            case .holdStill:
                aiState = .holdStill
                aiBannerText = "Hold still — focusing on equipment"
            case .sharp:
                aiState = .sharp
                aiBannerText = "Clear frame — checking equipment..."
            case .saved:
                aiState = .sharp
                aiBannerText = "Steady frame locked — verifying..."
            case .cameraLost:
                aiState = .cameraLost
                aiBannerText = "Camera feed interrupted — tap to retry"
            }
        case .debugStatus(let line):
            debugStatusLine = line
        case .captured(let jpegData, let slotId, let subjectLabel, let category, let sharpness, let facts):
            await handleAutoCapturedPhoto(
                jpegData: jpegData,
                slotId: slotId,
                subjectLabel: subjectLabel,
                category: category,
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
