import Foundation
import UIKit

final class LiveBackendServices: VisitRepository, ChecklistService, AuditSyncService, @unchecked Sendable {
    let client: APIClient
    private let store: LocalStorageStore

    init(client: APIClient, store: LocalStorageStore = LocalStorageStore()) {
        self.client = client
        self.store = store
    }

    // MARK: - Health & Media

    func pingHealth() async throws -> Bool {
        let baseURL = await client.currentBaseURL()
        struct HealthDTO: Decodable { let ok: Bool }
        let res = try await client.get(APIEndpoints.health(baseURL: baseURL), as: HealthDTO.self)
        return res.ok
    }

    func fetchPhotoData(visitId: String, photoId: String) async throws -> Data {
        let baseURL = await client.currentBaseURL()
        let url = APIEndpoints.photoBytes(baseURL: baseURL, visitId: visitId, photoId: photoId)
        return try await client.fetchAuthenticatedData(url)
    }

    func uploadQueuedJob(_ job: PendingUploadJob, language: String = "de") async throws -> Bool {
        let baseURL = await client.currentBaseURL()
        let fileURL = URL(fileURLWithPath: job.localFilePath)
        guard FileManager.default.fileExists(atPath: fileURL.path) else {
            return true
        }
        let data = try Data(contentsOf: fileURL)
        switch job.kind {
        case .photo:
            let url = APIEndpoints.uploadPhoto(baseURL: baseURL, visitId: job.visitId, deferRecompute: true)
            _ = try await client.uploadJPEG(
                url,
                jpegData: data,
                filename: job.filename,
                hintPartId: job.slotId,
                idempotencyKey: "ios-photo-\(job.id)"
            )
            return true
        case .audio:
            guard !data.isEmpty else { return true }
            let url = APIEndpoints.voiceNote(baseURL: baseURL, visitId: job.visitId, deferRecompute: true)
            _ = try await client.uploadVoiceNote(
                url,
                wavData: data,
                filename: job.filename,
                language: language,
                speaker: "consultant",
                idempotencyKey: "ios-audio-\(job.id)"
            )
            return true
        }
    }

    // MARK: - VisitRepository

    func fetchVisits() async throws -> [VisitSummary] {
        let baseURL = await client.currentBaseURL()
        let url = APIEndpoints.visits(baseURL: baseURL)
        let dtos = try await client.get(url, as: [VisitSummaryDTO].self)
        return dtos.map(VisitAdapter.mapVisitSummary)
    }

    func fetchObjectBrief(visitId: String) async throws -> ObjectBrief {
        let baseURL = await client.currentBaseURL()
        let url = APIEndpoints.checklistY(baseURL: baseURL, visitId: visitId)
        let dto = try await client.get(url, as: ChecklistYDTO.self)
        return VisitAdapter.mapObjectBrief(dto, baseURL: baseURL)
    }

    func updateVisitStatus(visitId: String, status: VisitStatus) async {
        // Server status is updated through submit/sync endpoints.
    }

    // MARK: - ChecklistService

    func fetchAndLockChecklist(for visit: VisitSummary) async throws -> AuditChecklist {
        let baseURL = await client.currentBaseURL()
        let checklistURL = APIEndpoints.checklistY(baseURL: baseURL, visitId: visit.id)
        let dto = try await client.get(checklistURL, as: ChecklistYDTO.self)
        let checklist = ChecklistAdapter.mapChecklistY(dto)
        try await store.saveChecklist(checklist)
        return checklist
    }

    func loadPersistedChecklist(visitId: String) async -> AuditChecklist? {
        await store.loadChecklist(visitId: visitId)
    }

    func saveChecklist(_ checklist: AuditChecklist) async throws {
        try await store.saveChecklist(checklist)
    }

    // MARK: - AuditSyncService

    func submitAudit(
        visitId: String,
        checklist: AuditChecklist,
        photos: [CapturedPhoto],
        audioNotes: [AudioNote],
        draftFacts: [OnDeviceDraftFact]
    ) async throws -> VerificationResult {
        let baseURL = await client.currentBaseURL()

        // 1. Upload captured photo bytes with defer_recompute=true so backend processes them in one parallel Gemini Vision batch.
        DebugLog.log("Submit", "step 1: uploading \(photos.count) photos")
        let uploadURL = APIEndpoints.uploadPhoto(baseURL: baseURL, visitId: visitId, deferRecompute: true)
        var serverPhotoIdsByClientId: [String: String] = [:]
        for photo in photos {
            let fileURL = photo.resolvedFileURL
            guard FileManager.default.fileExists(atPath: fileURL.path) else { continue }
            let data = UploadImageScaler.jpeg(try Data(contentsOf: fileURL))
            let uploaded = try await client.uploadJPEG(
                uploadURL,
                jpegData: data,
                filename: "\(photo.id).jpg",
                hintPartId: photo.slotId,
                idempotencyKey: "ios-photo-\(photo.id)"
            )
            serverPhotoIdsByClientId[photo.id] = uploaded.photo_id
        }

        // 2. Upload continuous walkthrough audio recordings with defer_recompute=true so backend processes everything in step 4.
        let pendingAudioNotes = audioNotes.filter { $0.syncState != .synced }
        DebugLog.log("Submit", "step 2: uploading \(pendingAudioNotes.count) pending audioNotes (total=\(audioNotes.count))")
        let voiceNoteURL = APIEndpoints.voiceNote(baseURL: baseURL, visitId: visitId, deferRecompute: true)
        for note in pendingAudioNotes {
            let fileURL = note.resolvedFileURL
            guard FileManager.default.fileExists(atPath: fileURL.path),
                  let wavData = try? Data(contentsOf: fileURL),
                  wavData.count > 44 else {
                continue
            }
            _ = try await client.uploadVoiceNote(
                voiceNoteURL,
                wavData: wavData,
                filename: fileURL.lastPathComponent,
                language: "de",
                speaker: "consultant",
                idempotencyKey: "ios-audio-\(note.id)"
            )
        }

        // 3. Remap optional on-device draft facts onto server-issued photo IDs and sync manual answers.
        let remappedFacts = draftFacts.map { fact in
            OnDeviceDraftFact(
                id: fact.id,
                key: fact.key,
                value: fact.value,
                confidence: fact.confidence,
                sourcePhotoId: fact.sourcePhotoId.flatMap { serverPhotoIdsByClientId[$0] },
                readableText: fact.readableText,
                capturedAt: fact.capturedAt,
                isValidated: false
            )
        }
        let batch = SyncBatchEncoder.buildBatch(
            checklist: checklist,
            photos: photos,
            audioNotes: audioNotes.filter { !($0.transcriptPreview?.isEmpty ?? true) },
            draftFacts: remappedFacts
        )
        DebugLog.log("Submit", "step 3: POST /sync")
        let syncURL = APIEndpoints.syncBatch(baseURL: baseURL, visitId: visitId)
        _ = try await client.post(
            syncURL,
            body: batch,
            idempotencyKey: batch.client_batch_id,
            as: SyncResponseDTO.self
        )

        // 4. Trigger single batch Gemini Vision + Rules + Adjudicator recompute and get authoritative ReadinessReport.
        DebugLog.log("Submit", "step 4: POST /process")
        let processURL = APIEndpoints.processVisit(baseURL: baseURL, visitId: visitId)
        let processed = try await client.postEmptyBody(
            processURL,
            idempotencyKey: "process-\(visitId)-\(UUID().uuidString)",
            timeoutInterval: 180,
            as: ProcessVisitResponseDTO.self
        )
        DebugLog.log("Submit", "step 4 done: processed=\(processed.processed_photo_ids.count) failed=\(processed.failed_photo_ids.count)")

        let updatedChecklist = ChecklistAdapter.mapChecklistY(processed.checklist_y)
        try? await store.saveChecklist(updatedChecklist)
        return VerificationAdapter.mapReadinessReport(processed.readiness)
    }

    func fetchVerification(visitId: String) async throws -> VerificationResult {
        let baseURL = await client.currentBaseURL()
        let readiness = try await client.get(
            APIEndpoints.readiness(baseURL: baseURL, visitId: visitId),
            as: ReadinessReportDTO.self
        )
        return VerificationAdapter.mapReadinessReport(readiness)
    }

    func patchChecklistItem(
        visitId: String,
        slot: ChecklistSlot,
        choice: String?,
        textValue: String?,
        markNotApplicable: Bool
    ) async throws {
        let targetItemId = slot.itemId ?? slot.id
        let baseURL = await client.currentBaseURL()
        let url = APIEndpoints.itemPatch(baseURL: baseURL, visitId: visitId, itemId: targetItemId)

        if markNotApplicable {
            let patch = ItemPatchDTO(
                expected_item_revision: max(1, slot.itemRevision),
                actor: "consultant",
                action: "mark_not_applicable",
                part_id: slot.partId,
                text_value: nil,
                selected_part_id: nil,
                checked: nil,
                attachment_ids: nil,
                signer_name: nil,
                note: slot.skipReason
            )
            try await client.patchEmptyResponse(url, body: patch, idempotencyKey: "patch-\(targetItemId)-\(UUID().uuidString)")
            return
        }

        // Use shorthand payload so optimistic revision mismatches never block quick field edits.
        struct ShorthandPatch: Encodable {
            let value: String?
            let resolved_by: String
        }
        let chosenValue = choice ?? textValue
        try await client.patchEmptyResponse(
            url,
            body: ShorthandPatch(value: chosenValue, resolved_by: "consultant"),
            idempotencyKey: "patch-\(targetItemId)-\(UUID().uuidString)"
        )
    }

    func resolveFlag(
        visitId: String,
        flagId: String,
        status: String,
        note: String?
    ) async throws {
        let cleanId = flagId.hasPrefix("flag:") ? String(flagId.dropFirst(5))
            : flagId.hasPrefix("flag-") ? String(flagId.dropFirst(5))
            : flagId
        let baseURL = await client.currentBaseURL()
        let url = APIEndpoints.flagPatch(baseURL: baseURL, visitId: visitId, flagId: cleanId)
        try await client.patchEmptyResponse(
            url,
            body: FlagPatchDTO(status: status, actor: "consultant", resolution_note: note),
            idempotencyKey: "flag-\(cleanId)-\(UUID().uuidString)"
        )
    }

    func completeVisit(visitId: String, forcePass: ForcePassRecord?) async throws {
        let baseURL = await client.currentBaseURL()
        let payload = SubmitVisitRequestDTO(
            submission_completeness: forcePass == nil ? "complete" : "exception",
            exception_reason: forcePass?.reason.rawValue,
            exception_note: forcePass?.note,
            overridden_issue_ids: forcePass?.overriddenIssueIds ?? []
        )
        let submitURL = APIEndpoints.submitVisit(baseURL: baseURL, visitId: visitId)
        _ = try await client.postEmptyResponse(
            submitURL,
            body: payload,
            idempotencyKey: "submit-\(visitId)-\(UUID().uuidString)"
        )
    }
}

/// Shrinks the upload copy (12 MP, 2-4 MB) for the hotspot; the full-size original stays on the
/// iPhone as evidence. 2400 px keeps nameplates and meter numbers readable for the vision model.
enum UploadImageScaler {
    static func jpeg(_ data: Data, maxEdge: CGFloat = 2400, quality: CGFloat = 0.85) -> Data {
        guard let image = UIImage(data: data) else { return data }
        let longEdge = max(image.size.width, image.size.height)
        guard longEdge > maxEdge else { return data }
        let scale = maxEdge / longEdge
        let size = CGSize(width: (image.size.width * scale).rounded(), height: (image.size.height * scale).rounded())
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        let resized = UIGraphicsImageRenderer(size: size, format: format).image { _ in
            image.draw(in: CGRect(origin: .zero, size: size))
        }
        return resized.jpegData(compressionQuality: quality) ?? data
    }
}
