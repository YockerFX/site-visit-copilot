import Foundation

actor LocalStorageStore {
    let rootURL: URL
    private let fileManager = FileManager.default
    private let encoder: JSONEncoder
    private let decoder: JSONDecoder

    init(rootURL: URL? = nil) {
        if let rootURL {
            self.rootURL = rootURL
        } else {
            let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
                ?? FileManager.default.temporaryDirectory
            self.rootURL = appSupport.appendingPathComponent("SiteVisitData", isDirectory: true)
        }
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        self.encoder = encoder

        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        self.decoder = decoder
    }

    var checklistsDir: URL { rootURL.appendingPathComponent("checklists", isDirectory: true) }
    var sessionsDir: URL { rootURL.appendingPathComponent("sessions", isDirectory: true) }
    var mediaDir: URL { rootURL.appendingPathComponent("media", isDirectory: true) }
    var queueDir: URL { rootURL.appendingPathComponent("queue", isDirectory: true) }
    var manifestURL: URL { queueDir.appendingPathComponent("manifest.json") }

    func ensureDirectories() throws {
        for dir in [rootURL, checklistsDir, sessionsDir, mediaDir, queueDir] {
            if !fileManager.fileExists(atPath: dir.path) {
                try fileManager.createDirectory(at: dir, withIntermediateDirectories: true)
            }
        }
    }

    func saveChecklist(_ checklist: AuditChecklist) throws {
        try ensureDirectories()
        let url = checklistsDir.appendingPathComponent("\(safeID(checklist.visitId)).json")
        let data = try encoder.encode(checklist)
        try data.write(to: url, options: .atomic)
    }

    func loadChecklist(visitId: String) -> AuditChecklist? {
        let url = checklistsDir.appendingPathComponent("\(safeID(visitId)).json")
        guard let data = try? Data(contentsOf: url) else { return nil }
        return try? decoder.decode(AuditChecklist.self, from: data)
    }

    func saveSession(_ snapshot: AuditSessionSnapshot) throws {
        try ensureDirectories()
        let url = sessionsDir.appendingPathComponent("\(safeID(snapshot.visitId)).json")
        let data = try encoder.encode(snapshot)
        try data.write(to: url, options: .atomic)
    }

    func loadSession(visitId: String) -> AuditSessionSnapshot? {
        let url = sessionsDir.appendingPathComponent("\(safeID(visitId)).json")
        guard let data = try? Data(contentsOf: url) else { return nil }
        return try? decoder.decode(AuditSessionSnapshot.self, from: data)
    }

    func writeMedia(data: Data, clientId: String, fileExtension: String) throws -> URL {
        try ensureDirectories()
        let destination = mediaDir.appendingPathComponent("\(clientId).\(fileExtension)")
        try data.write(to: destination, options: .atomic)
        return destination
    }

    func copyMedia(from sourceURL: URL, clientId: String, fileExtension: String) throws -> URL {
        try ensureDirectories()
        let destination = mediaDir.appendingPathComponent("\(clientId).\(fileExtension)")
        if fileManager.fileExists(atPath: destination.path) {
            try fileManager.removeItem(at: destination)
        }
        try fileManager.copyItem(at: sourceURL, to: destination)
        return destination
    }

    func saveManifest(_ jobs: [PendingUploadJob]) throws {
        try ensureDirectories()
        let data = try encoder.encode(jobs)
        try data.write(to: manifestURL, options: .atomic)
    }

    func loadManifest() -> [PendingUploadJob] {
        guard let data = try? Data(contentsOf: manifestURL) else { return [] }
        return (try? decoder.decode([PendingUploadJob].self, from: data)) ?? []
    }

    func clearAll() throws {
        if fileManager.fileExists(atPath: rootURL.path) {
            try fileManager.removeItem(at: rootURL)
        }
        try ensureDirectories()
    }

    private func safeID(_ raw: String) -> String {
        raw.replacingOccurrences(of: "/", with: "_")
    }
}

enum UploadJobKind: String, Codable, Sendable {
    case photo
    case audio
}

struct PendingUploadJob: Identifiable, Codable, Equatable, Sendable {
    let id: String // Stable client UUID used as Idempotency-Key
    let visitId: String
    let kind: UploadJobKind
    let slotId: String?
    let zoneId: String?
    let localFilePath: String
    let filename: String
    let createdAt: Date
    var state: SyncItemState
    var attemptCount: Int
    var nextRetryAt: Date?
}
