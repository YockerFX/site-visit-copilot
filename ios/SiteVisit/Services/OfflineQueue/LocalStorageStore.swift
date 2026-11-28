import Foundation

enum DeviceStorageCheck {
    static let minimumRecommendedBytes: Int64 = 1_073_741_824 // 1 GB

    static func availableBytes(at url: URL? = nil) -> Int64? {
        let target = url
            ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? FileManager.default.temporaryDirectory
        guard let values = try? target.resourceValues(
            forKeys: [.volumeAvailableCapacityForImportantUsageKey, .volumeAvailableCapacityKey]
        ) else {
            return nil
        }
        if let important = values.volumeAvailableCapacityForImportantUsage, important > 0 {
            return important
        }
        if let regular = values.volumeAvailableCapacity {
            return Int64(regular)
        }
        return nil
    }

    static func lowSpaceWarningMessage(availableBytes: Int64?) -> String? {
        guard let availableBytes, availableBytes < minimumRecommendedBytes else { return nil }
        let freeMB = max(0, availableBytes / 1_048_576)
        return "Low storage on iPhone (\(freeMB) MB free). Free up at least 1 GB before starting this visit to avoid losing photos."
    }
}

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
        let protectionAttributes: [FileAttributeKey: Any] = [
            .protectionKey: FileProtectionType.completeUntilFirstUserAuthentication
        ]
        for dir in [rootURL, checklistsDir, sessionsDir, mediaDir, queueDir] {
            if !fileManager.fileExists(atPath: dir.path) {
                try fileManager.createDirectory(
                    at: dir,
                    withIntermediateDirectories: true,
                    attributes: protectionAttributes
                )
            } else {
                try? fileManager.setAttributes(protectionAttributes, ofItemAtPath: dir.path)
            }
        }
    }

    func saveChecklist(_ checklist: AuditChecklist) throws {
        try ensureDirectories()
        let url = checklistsDir.appendingPathComponent("\(safeID(checklist.visitId)).json")
        let data = try encoder.encode(checklist)
        try data.write(to: url, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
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
        try data.write(to: url, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }

    func loadSession(visitId: String) -> AuditSessionSnapshot? {
        let url = sessionsDir.appendingPathComponent("\(safeID(visitId)).json")
        guard let data = try? Data(contentsOf: url) else { return nil }
        return try? decoder.decode(AuditSessionSnapshot.self, from: data)
    }

    func writeMedia(data: Data, clientId: String, fileExtension: String) throws -> URL {
        try ensureDirectories()
        let destination = mediaDir.appendingPathComponent("\(clientId).\(fileExtension)")
        try data.write(to: destination, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
        return destination
    }

    func copyMedia(from sourceURL: URL, clientId: String, fileExtension: String) throws -> URL {
        try ensureDirectories()
        let destination = mediaDir.appendingPathComponent("\(clientId).\(fileExtension)")
        if fileManager.fileExists(atPath: destination.path) {
            try fileManager.removeItem(at: destination)
        }
        try fileManager.copyItem(at: sourceURL, to: destination)
        try? fileManager.setAttributes(
            [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication],
            ofItemAtPath: destination.path
        )
        return destination
    }

    func saveManifest(_ jobs: [PendingUploadJob]) throws {
        try ensureDirectories()
        let data = try encoder.encode(jobs)
        try data.write(to: manifestURL, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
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
    var lastError: String?
    var isPermanentFailure: Bool

    init(
        id: String,
        visitId: String,
        kind: UploadJobKind,
        slotId: String?,
        zoneId: String?,
        localFilePath: String,
        filename: String,
        createdAt: Date,
        state: SyncItemState,
        attemptCount: Int,
        nextRetryAt: Date?,
        lastError: String? = nil,
        isPermanentFailure: Bool = false
    ) {
        self.id = id
        self.visitId = visitId
        self.kind = kind
        self.slotId = slotId
        self.zoneId = zoneId
        self.localFilePath = localFilePath
        self.filename = filename
        self.createdAt = createdAt
        self.state = state
        self.attemptCount = attemptCount
        self.nextRetryAt = nextRetryAt
        self.lastError = lastError
        self.isPermanentFailure = isPermanentFailure
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(String.self, forKey: .id)
        visitId = try container.decode(String.self, forKey: .visitId)
        kind = try container.decode(UploadJobKind.self, forKey: .kind)
        slotId = try container.decodeIfPresent(String.self, forKey: .slotId)
        zoneId = try container.decodeIfPresent(String.self, forKey: .zoneId)
        localFilePath = try container.decode(String.self, forKey: .localFilePath)
        filename = try container.decode(String.self, forKey: .filename)
        createdAt = try container.decode(Date.self, forKey: .createdAt)
        state = try container.decode(SyncItemState.self, forKey: .state)
        attemptCount = try container.decode(Int.self, forKey: .attemptCount)
        nextRetryAt = try container.decodeIfPresent(Date.self, forKey: .nextRetryAt)
        lastError = try container.decodeIfPresent(String.self, forKey: .lastError)
        isPermanentFailure = try container.decodeIfPresent(Bool.self, forKey: .isPermanentFailure) ?? false
    }

    func resolvedFileURL(mediaDir: URL) -> URL {
        let direct = URL(fileURLWithPath: localFilePath)
        if FileManager.default.fileExists(atPath: direct.path) {
            return direct
        }
        return mediaDir.appendingPathComponent(filename)
    }
}
