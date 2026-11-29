import Foundation

final class LiveBackendServices: VisitRepository, ChecklistService, AuditSyncService, @unchecked Sendable {
    private let client: APIClient
    private let store: LocalStorageStore
    private let flushBeforeSync: (@Sendable (String) async -> Void)?

    init(
        client: APIClient,
        store: LocalStorageStore = LocalStorageStore(),
        flushBeforeSync: (@Sendable (String) async -> Void)? = nil
    ) {
        self.client = client
        self.store = store
        self.flushBeforeSync = flushBeforeSync
    }

    // MARK: - VisitRepository

    func fetchVisits() async throws -> [VisitSummary] {
        let baseURL = await client.baseURL()
        let url = APIEndpoints.visits(baseURL: baseURL)
        let dtos = try await client.get(url, as: [VisitSummaryDTO].self)
        return dtos.map(VisitAdapter.mapVisitSummary)
    }

    func fetchObjectBrief(visitId: String) async throws -> ObjectBrief {
        let baseURL = await client.baseURL()
        let url = APIEndpoints.checklistY(baseURL: baseURL, visitId: visitId)
        let dto = try await client.get(url, as: ChecklistYDTO.self)
        return VisitAdapter.mapObjectBrief(dto)
    }

    func updateVisitStatus(visitId: String, status: VisitStatus) async {
        // Server status is updated through submit/sync endpoints.
    }

    // MARK: - ChecklistService

    func fetchAndLockChecklist(for visit: VisitSummary) async throws -> AuditChecklist {
        if let persisted = await store.loadChecklist(visitId: visit.id) {
            return persisted
        }

        let baseURL = await client.baseURL()
        let checklist: AuditChecklist
        do {
            let packetURL = APIEndpoints.packet(baseURL: baseURL, visitId: visit.id, jobTypes: visit.jobTypes)
            let packet = try await client.get(packetURL, as: VisitPacketDTO.self)
            checklist = ChecklistAdapter.mapPacket(packet)
        } catch {
            let checklistURL = APIEndpoints.checklistY(baseURL: baseURL, visitId: visit.id)
            let dto = try await client.get(checklistURL, as: ChecklistYDTO.self)
            checklist = ChecklistAdapter.mapChecklistY(dto)
        }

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
        // Flush photo and audio jobs first so the backend has photo bytes and transcripts before building follow-ups.
        await flushBeforeSync?(visitId)

        var mergedAudioNotes = audioNotes
        if let persistedSession = await store.loadSession(visitId: visitId) {
            let transcriptsById = Dictionary(
                uniqueKeysWithValues: persistedSession.audioNotes.map { ($0.id, $0.transcriptPreview) }
            )
            for index in mergedAudioNotes.indices {
                if mergedAudioNotes[index].transcriptPreview == nil,
                   let stored = transcriptsById[mergedAudioNotes[index].id] ?? nil {
                    mergedAudioNotes[index].transcriptPreview = stored
                }
            }
        }

        let baseURL = await client.baseURL()
        let batch = SyncBatchEncoder.buildBatch(
            checklist: checklist,
            photos: photos,
            audioNotes: mergedAudioNotes,
            draftFacts: draftFacts
        )
        let syncURL = APIEndpoints.syncBatch(baseURL: baseURL, visitId: visitId)
        let syncResponse = try await client.post(
            syncURL,
            body: batch,
            idempotencyKey: batch.client_batch_id,
            as: SyncResponseDTO.self
        )

        let fetchedFollowUps = try? await client.get(
            APIEndpoints.followUps(baseURL: baseURL, visitId: visitId),
            as: [FollowUpDTO].self
        )
        let effectiveFollowUps: [FollowUpDTO]
        if let fetchedFollowUps, !fetchedFollowUps.isEmpty {
            effectiveFollowUps = fetchedFollowUps
        } else {
            effectiveFollowUps = syncResponse.followups ?? []
        }

        var flags: [FlagDTO] = []
        if let checklistY = try? await client.get(
            APIEndpoints.checklistY(baseURL: baseURL, visitId: visitId),
            as: ChecklistYDTO.self
        ) {
            flags = checklistY.flags ?? []
        }

        return VerificationAdapter.mapVerificationResult(
            visitId: visitId,
            followUps: effectiveFollowUps,
            flags: flags
        )
    }

    func fetchVerification(visitId: String) async throws -> VerificationResult {
        let baseURL = await client.baseURL()
        let followUps = (try? await client.get(
            APIEndpoints.followUps(baseURL: baseURL, visitId: visitId),
            as: [FollowUpDTO].self
        )) ?? []

        let checklistY = try await client.get(
            APIEndpoints.checklistY(baseURL: baseURL, visitId: visitId),
            as: ChecklistYDTO.self
        )

        return VerificationAdapter.mapVerificationResult(
            visitId: visitId,
            followUps: followUps,
            flags: checklistY.flags ?? []
        )
    }

    func completeVisit(visitId: String, forcePass: ForcePassRecord?) async throws {
        let baseURL = await client.baseURL()
        let payload = SubmitVisitRequestDTO(
            submission_completeness: forcePass == nil ? "complete" : "exception",
            exception_reason: forcePass?.reason.rawValue,
            exception_note: forcePass?.note,
            overridden_issue_ids: forcePass?.overriddenIssueIds ?? []
        )
        let submitURL = APIEndpoints.submitVisit(baseURL: baseURL, visitId: visitId)

        do {
            _ = try await client.postEmptyResponse(
                submitURL,
                body: payload,
                idempotencyKey: "submit-\(visitId)-\(UUID().uuidString)"
            )
        } catch APIClientError.httpStatus(404, _) {
            // Spec 06 Section 4 fallback when /submit is not yet mounted on teammate server.
            guard let forcePass else { return }
            let note = "Field exception (\(forcePass.reason.label)): \(forcePass.note)"
            for issueId in forcePass.overriddenIssueIds where issueId.hasPrefix("flag-") {
                let flagId = String(issueId.dropFirst("flag-".count))
                let patchURL = APIEndpoints.flagPatch(baseURL: baseURL, visitId: visitId, flagId: flagId)
                try? await client.patchEmptyResponse(
                    patchURL,
                    body: FlagPatchDTO(status: "resolved", actor: "consultant", resolution_note: note),
                    idempotencyKey: "flag-\(flagId)-\(UUID().uuidString)"
                )
            }
        }
    }
}
