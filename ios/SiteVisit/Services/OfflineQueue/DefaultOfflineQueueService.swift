import Foundation
import Network

enum UploadJobOutcome: Equatable, Sendable {
    case acknowledged
    case retryableFailure(reason: String)
    case permanentFailure(reason: String)
    /// HTTP 401: keep the job pending and stop uploading until the user signs in again.
    case awaitingSignIn
}

typealias UploadJobTransport = @Sendable (PendingUploadJob) async throws -> UploadJobOutcome

actor DefaultOfflineQueueService: OfflineQueueService {
    private let store: LocalStorageStore
    private let transport: UploadJobTransport
    private let pathMonitor: NWPathMonitor?
    private let monitorQueue = DispatchQueue(label: "com.reonic.sitevisit.network-monitor")

    private var jobs: [PendingUploadJob] = []
    private var hasLoadedManifest = false
    private var isPathOnline = true
    private var simulatedOffline = false
    private var lastSyncedAt: Date?
    private var isFlushing = false
    private var isAwaitingSignIn = false

    init(
        store: LocalStorageStore = LocalStorageStore(),
        startNetworkMonitor: Bool = true,
        transport: @escaping UploadJobTransport
    ) {
        self.store = store
        self.transport = transport

        if startNetworkMonitor {
            let monitor = NWPathMonitor()
            self.pathMonitor = monitor
            monitor.pathUpdateHandler = { [weak self] path in
                let online = path.status == .satisfied
                Task {
                    await self?.handleConnectivityChange(isOnline: online)
                }
            }
            monitor.start(queue: monitorQueue)
        } else {
            self.pathMonitor = nil
        }

        Task {
            await self.loadInitialManifest()
        }
    }

    deinit {
        pathMonitor?.cancel()
    }

    private func loadInitialManifest() async {
        guard !hasLoadedManifest else { return }
        jobs = await store.loadManifest()
        hasLoadedManifest = true
    }

    private func ensureLoaded() async {
        if !hasLoadedManifest {
            jobs = await store.loadManifest()
            hasLoadedManifest = true
        }
    }

    private func handleConnectivityChange(isOnline: Bool) async {
        isPathOnline = isOnline
        if isOnline && !simulatedOffline {
            await flushPendingJobs()
        }
    }

    func enqueuePhoto(
        visitId: String,
        slotId: String?,
        jpegData: Data,
        filename: String,
        category: EquipmentCategory?,
        source: CaptureSource,
        sharpnessScore: Double?
    ) async throws -> CapturedPhoto {
        await ensureLoaded()
        try ImageHygiene.validateFilename(filename)

        let sanitizedData: Data
        if let cleaned = try? ImageHygiene.sanitizeJPEG(data: jpegData) {
            sanitizedData = cleaned
        } else {
            sanitizedData = jpegData
        }

        let clientId = UUID().uuidString
        let fileURL = try await store.writeMedia(data: sanitizedData, clientId: clientId, fileExtension: "jpg")

        let job = PendingUploadJob(
            id: clientId,
            visitId: visitId,
            kind: .photo,
            slotId: slotId,
            zoneId: nil,
            localFilePath: fileURL.path,
            filename: "\(clientId).jpg",
            createdAt: Date(),
            state: .capturedOffline,
            attemptCount: 0,
            nextRetryAt: nil
        )
        jobs.append(job)
        try await store.saveManifest(jobs)

        return CapturedPhoto(
            id: clientId,
            visitId: visitId,
            slotId: slotId,
            detectedCategory: category,
            localFilePath: fileURL.path,
            capturedAt: job.createdAt,
            source: source,
            sharpnessScore: sharpnessScore,
            syncState: .capturedOffline
        )
    }

    func enqueueAudio(
        visitId: String,
        zoneId: String?,
        slotId: String?,
        sourceURL: URL,
        durationSeconds: TimeInterval,
        transcriptPreview: String?
    ) async throws -> AudioNote {
        await ensureLoaded()
        try ImageHygiene.validateFilename(sourceURL.lastPathComponent)

        let clientId = UUID().uuidString
        let rawExtension = sourceURL.pathExtension.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let fileExtension = rawExtension.isEmpty ? "wav" : rawExtension
        let destinationURL: URL
        if FileManager.default.fileExists(atPath: sourceURL.path) {
            destinationURL = try await store.copyMedia(from: sourceURL, clientId: clientId, fileExtension: fileExtension)
        } else {
            destinationURL = try await store.writeMedia(data: Data(), clientId: clientId, fileExtension: fileExtension)
        }

        let job = PendingUploadJob(
            id: clientId,
            visitId: visitId,
            kind: .audio,
            slotId: slotId,
            zoneId: zoneId,
            localFilePath: destinationURL.path,
            filename: "\(clientId).\(fileExtension)",
            createdAt: Date(),
            state: .capturedOffline,
            attemptCount: 0,
            nextRetryAt: nil
        )
        jobs.append(job)
        try await store.saveManifest(jobs)

        return AudioNote(
            id: clientId,
            visitId: visitId,
            zoneId: zoneId,
            slotId: slotId,
            localFilePath: destinationURL.path,
            durationSeconds: durationSeconds,
            capturedAt: job.createdAt,
            transcriptPreview: transcriptPreview,
            syncState: .capturedOffline
        )
    }

    func flushPendingJobs() async {
        await flushPendingJobs(forVisitId: nil)
    }

    func flushPendingJobs(forVisitId visitId: String?) async {
        await ensureLoaded()
        guard isPathOnline, !simulatedOffline, !isFlushing, !isAwaitingSignIn else { return }
        isFlushing = true
        defer { isFlushing = false }

        let now = Date()
        for index in jobs.indices {
            let job = jobs[index]
            if let visitId, job.visitId != visitId { continue }
            guard job.state == .capturedOffline || (job.state == .failed && !job.isPermanentFailure) else {
                continue
            }
            if let retryAt = job.nextRetryAt, retryAt > now { continue }

            jobs[index].state = .syncing
            try? await store.saveManifest(jobs)

            do {
                let outcome = try await transport(jobs[index])
                switch outcome {
                case .acknowledged:
                    jobs[index].state = .synced
                    jobs[index].nextRetryAt = nil
                    jobs[index].lastError = nil
                    jobs[index].isPermanentFailure = false
                    lastSyncedAt = Date()
                case .retryableFailure(let reason):
                    markRetry(&jobs[index], reason: reason)
                case .permanentFailure(let reason):
                    markPermanentFailure(&jobs[index], reason: reason)
                case .awaitingSignIn:
                    jobs[index].state = .capturedOffline
                    jobs[index].nextRetryAt = nil
                    jobs[index].lastError = nil
                    isAwaitingSignIn = true
                }
            } catch {
                markRetry(&jobs[index], reason: error.localizedDescription)
            }
            try? await store.saveManifest(jobs)
            if isAwaitingSignIn { break }
        }
    }

    /// Pauses uploads after a 401 seen outside the queue (for example while loading visits).
    func markAwaitingSignIn() {
        isAwaitingSignIn = true
    }

    /// Call after a successful sign-in: uploads resume and every pending job is retried.
    func resumeAfterSignIn() async {
        isAwaitingSignIn = false
        await flushPendingJobs()
    }

    var isWaitingForSignIn: Bool { isAwaitingSignIn }

    func retryFailedJobs() async {
        await ensureLoaded()
        for index in jobs.indices where jobs[index].state == .failed {
            jobs[index].isPermanentFailure = false
            jobs[index].nextRetryAt = nil
        }
        try? await store.saveManifest(jobs)
        await flushPendingJobs()
    }

    func loadSessionSnapshot(visitId: String) async -> AuditSessionSnapshot? {
        await store.loadSession(visitId: visitId)
    }

    func saveSessionSnapshot(_ snapshot: AuditSessionSnapshot) async throws {
        try await store.saveSession(snapshot)
    }

    func currentSnapshot() async -> SyncQueueSnapshot {
        await ensureLoaded()
        let pending = jobs.filter { $0.state == .capturedOffline }.count
        let syncing = jobs.filter { $0.state == .syncing }.count
        let failedJobs = jobs.filter { $0.state == .failed }
        let uploaded = jobs.filter { $0.state == .synced }.count
        let failureReason = failedJobs.first(where: { $0.isPermanentFailure })?.lastError
            ?? failedJobs.first?.lastError

        return SyncQueueSnapshot(
            isOnline: isPathOnline && !simulatedOffline,
            pendingCount: pending,
            syncingCount: syncing,
            failedCount: failedJobs.count,
            uploadedCount: uploaded,
            lastSyncedAt: lastSyncedAt,
            lastFailureReason: failureReason
        )
    }

    func setSimulatedOffline(_ offline: Bool) async {
        simulatedOffline = offline
        if !offline && isPathOnline {
            await flushPendingJobs()
        }
    }

    func clearAllLocalData() async throws {
        jobs.removeAll()
        hasLoadedManifest = true
        lastSyncedAt = nil
        try await store.clearAll()
    }

    func allJobs() async -> [PendingUploadJob] {
        await ensureLoaded()
        return jobs
    }

    private func markRetry(_ job: inout PendingUploadJob, reason: String) {
        job.attemptCount += 1
        job.state = .failed
        job.isPermanentFailure = false
        job.lastError = reason
        let delay = min(60.0, pow(2.0, Double(job.attemptCount)))
        job.nextRetryAt = Date().addingTimeInterval(delay)
    }

    private func markPermanentFailure(_ job: inout PendingUploadJob, reason: String) {
        job.attemptCount += 1
        job.state = .failed
        job.isPermanentFailure = true
        job.lastError = reason
        job.nextRetryAt = nil
    }
}
