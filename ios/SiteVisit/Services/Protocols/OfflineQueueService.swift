import Foundation

protocol OfflineQueueService: AnyObject, Sendable {
    func enqueuePhoto(
        visitId: String,
        slotId: String?,
        jpegData: Data,
        filename: String,
        category: EquipmentCategory?,
        source: CaptureSource,
        sharpnessScore: Double?
    ) async throws -> CapturedPhoto

    func enqueueAudio(
        visitId: String,
        zoneId: String?,
        slotId: String?,
        sourceURL: URL,
        durationSeconds: TimeInterval,
        transcriptPreview: String?
    ) async throws -> AudioNote

    func flushPendingJobs() async
    func flushPendingJobs(forVisitId visitId: String?) async
    func retryFailedJobs() async
    func loadSessionSnapshot(visitId: String) async -> AuditSessionSnapshot?
    func saveSessionSnapshot(_ snapshot: AuditSessionSnapshot) async throws
    func currentSnapshot() async -> SyncQueueSnapshot
    func setSimulatedOffline(_ offline: Bool) async
    func clearAllLocalData() async throws
}
