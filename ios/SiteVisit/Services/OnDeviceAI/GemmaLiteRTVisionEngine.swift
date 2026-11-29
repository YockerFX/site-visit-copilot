import Foundation
import Darwin
import Observation
import UIKit

enum GemmaResponseParser {
    private struct RawFact: Decodable {
        let key: String
        let value: String
        let confidence: Double?
    }

    private struct RawPayload: Decodable {
        let site_evidence: Bool?
        let slot_num: Int?
        let slot_id: String?
        let subject: String?
        let category: String?
        let confidence: Double?
        let summary: String?
        let facts: [RawFact]?
        let readable_text: [String]?
    }

    static func parse(
        rawOutput: String,
        pendingSlots: [ChecklistSlot] = [],
        engineName: String = "Gemma 4 E2B (LiteRT-LM)",
        latencyMilliseconds: Int = 0
    ) -> VisionRecognitionResult {
        let cleaned = stripMarkdownFences(rawOutput)
        guard let data = cleaned.data(using: .utf8),
              let decoded = try? JSONDecoder().decode(RawPayload.self, from: data) else {
            return parseTruncatedFallback(
                rawOutput: rawOutput,
                pendingSlots: pendingSlots,
                engineName: engineName,
                latencyMilliseconds: latencyMilliseconds
            )
        }

        let subject = decoded.subject?.trimmingCharacters(in: .whitespacesAndNewlines)
        let summary = decoded.summary?.trimmingCharacters(in: .whitespacesAndNewlines)
        let effectiveSubject = (subject?.isEmpty == false ? subject : nil) ?? (summary?.isEmpty == false ? summary : nil)

        // 1. Resolve explicit numbered slot_num (1...N) or explicit slot_id
        var matchedSlotId: String?
        if let slotNum = decoded.slot_num, slotNum >= 1, slotNum <= pendingSlots.count {
            matchedSlotId = pendingSlots[slotNum - 1].id
        } else if let rawSlot = decoded.slot_id?.trimmingCharacters(in: .whitespacesAndNewlines),
                  !rawSlot.isEmpty,
                  !["none", "null", "other", "0"].contains(rawSlot.lowercased()) {
            matchedSlotId = rawSlot
        }

        let category = decoded.category.flatMap(EquipmentCategory.init(rawValue:)) ?? .other
        let readableText = decoded.readable_text ?? []

        // Accept any free-form key/value observations from the model (always untrusted drafts).
        var validFacts: [OnDeviceDraftFact] = []
        let baseConfidence = min(1.0, max(0.0, decoded.confidence ?? 0.75))
        for rawFact in decoded.facts ?? [] {
            let key = rawFact.key.trimmingCharacters(in: .whitespacesAndNewlines)
            let value = rawFact.value.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !key.isEmpty, !value.isEmpty, value.lowercased() != "unknown" else { continue }
            validFacts.append(
                OnDeviceDraftFact(
                    key: key,
                    value: value,
                    confidence: min(1.0, max(0.0, rawFact.confidence ?? baseConfidence)),
                    readableText: readableText,
                    isValidated: false
                )
            )
        }

        let rawSiteEvidence = decoded.site_evidence ?? (matchedSlotId != nil || category != .other)
        let ignoredSubjects: Set<String> = ["none", "null", "other", "unknown", "unrelated", "nothing", "desk", "laptop", "keyboard", "hand", "face", "floor"]
        let hasSubstantiveSubject = effectiveSubject.map { !ignoredSubjects.contains($0.lowercased()) } ?? false
        let isSiteEvidence = rawSiteEvidence || (hasSubstantiveSubject && (!validFacts.isEmpty || (decoded.confidence ?? 0) >= 0.75))

        // 2. Dynamic fuzzy alignment against pending checklist slots if no explicit slot_num
        if matchedSlotId == nil && !pendingSlots.isEmpty && (isSiteEvidence || hasSubstantiveSubject) {
            let observedText = [
                effectiveSubject ?? "",
                summary ?? "",
                validFacts.map { "\($0.key) \($0.value)" }.joined(separator: " "),
                readableText.joined(separator: " "),
            ].joined(separator: " ")
            matchedSlotId = bestFuzzySlotMatch(observedText: observedText, pendingSlots: pendingSlots)
        }

        let effectiveSiteEvidence = isSiteEvidence || matchedSlotId != nil
        let hasMatch = matchedSlotId != nil || category != .other || effectiveSiteEvidence
        let confidence = min(1.0, max(0.0, decoded.confidence ?? (hasMatch ? 0.75 : 0.0)))

        return VisionRecognitionResult(
            matchedSlotId: matchedSlotId,
            isSiteEvidence: effectiveSiteEvidence,
            dynamicSubject: effectiveSubject,
            category: category,
            confidence: confidence,
            summary: summary ?? effectiveSubject,
            draftFacts: validFacts,
            readableText: readableText,
            latencyMilliseconds: latencyMilliseconds,
            engineName: engineName
        )
    }

    /// Dynamically aligns free-form Gemma observations to the closest pending checklist slot by token overlap.
    static func bestFuzzySlotMatch(observedText: String, pendingSlots: [ChecklistSlot]) -> String? {
        let stopWords: Set<String> = [
            "the", "and", "for", "with", "from", "into", "this", "that", "view", "photo",
            "capture", "show", "showing", "visible", "room", "interior", "area", "side",
            "full", "open", "near", "take", "close", "unit", "system", "equipment"
        ]
        func tokens(of text: String) -> Set<String> {
            let parts = text.lowercased().components(separatedBy: CharacterSet.alphanumerics.inverted)
            return Set(parts.filter { $0.count >= 3 && !stopWords.contains($0) })
        }

        let observedTokens = tokens(of: observedText)
        guard !observedTokens.isEmpty else { return nil }

        // Expand common domain synonyms dynamically so e.g. "boiler"/"heating"/"furnace"/"piping" match heating slots
        var expanded = observedTokens
        let synonymGroups: [[String]] = [
            ["boiler", "heater", "heating", "furnace", "radiator", "piping", "pipes", "tank", "mechanical"],
            ["meter", "cabinet", "panel", "breaker", "fuse", "electrical", "switchboard", "wiring", "zähler"],
            ["roof", "tiles", "shingles", "gutter", "chimney", "corrugated", "attic", "dach"],
            ["outdoor", "facade", "exterior", "garden", "wall", "yard", "heatpump", "compressor"],
            ["hak", "connection", "main", "amperage", "ampere", "nh00"],
        ]
        for group in synonymGroups {
            if !observedTokens.isDisjoint(with: group) {
                expanded.formUnion(group)
            }
        }

        var bestId: String?
        var bestScore = 0
        for slot in pendingSlots {
            let slotTokens = tokens(of: "\(slot.id) \(slot.title) \(slot.prompt)")
            let overlap = expanded.intersection(slotTokens).count
            if overlap > bestScore {
                bestScore = overlap
                bestId = slot.id
            }
        }
        return bestScore >= 2 ? bestId : nil
    }

    static func stripMarkdownFences(_ raw: String) -> String {
        var text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if text.hasPrefix("```") {
            if let newline = text.firstIndex(of: "\n") {
                text = String(text[text.index(after: newline)...])
            }
            if let closing = text.range(of: "```", options: .backwards) {
                text = String(text[..<closing.lowerBound])
            }
        }
        if let startBrace = text.firstIndex(of: "{"),
           let endBrace = text.lastIndex(of: "}") {
            return String(text[startBrace...endBrace])
        }
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private static func parseTruncatedFallback(
        rawOutput: String,
        pendingSlots: [ChecklistSlot],
        engineName: String,
        latencyMilliseconds: Int
    ) -> VisionRecognitionResult {
        func extract(_ pattern: String) -> String? {
            guard let regex = try? NSRegularExpression(pattern: pattern, options: [.caseInsensitive]) else { return nil }
            let range = NSRange(rawOutput.startIndex..<rawOutput.endIndex, in: rawOutput)
            guard let match = regex.firstMatch(in: rawOutput, options: [], range: range),
                  match.numberOfRanges > 1,
                  let capture = Range(match.range(at: 1), in: rawOutput) else { return nil }
            return String(rawOutput[capture])
        }

        let siteEvidence = extract(#""site_evidence"\s*:\s*(true|false)"#)?.lowercased() == "true"
        let slotNum = extract(#""slot_num"\s*:\s*(\d+)"#).flatMap(Int.init)
        let subject = extract(#""subject"\s*:\s*"([^"]+)""#)
        let rawSlot = extract(#""slot_id"\s*:\s*"([^"]+)""#)?.trimmingCharacters(in: .whitespacesAndNewlines)

        var matchedSlotId: String?
        if let slotNum, slotNum >= 1, slotNum <= pendingSlots.count {
            matchedSlotId = pendingSlots[slotNum - 1].id
        } else if let rawSlot, !rawSlot.isEmpty,
                  !["none", "null", "other", "0"].contains(rawSlot.lowercased()) {
            matchedSlotId = rawSlot
        } else if siteEvidence, let subject {
            matchedSlotId = bestFuzzySlotMatch(observedText: subject, pendingSlots: pendingSlots)
        }

        guard matchedSlotId != nil || siteEvidence else {
            return .empty(engineName: engineName, latencyMilliseconds: latencyMilliseconds)
        }

        let conf = extract(#""confidence"\s*:\s*([0-9.]+)"#).flatMap(Double.init) ?? 0.75
        return VisionRecognitionResult(
            matchedSlotId: matchedSlotId,
            isSiteEvidence: siteEvidence || matchedSlotId != nil,
            dynamicSubject: subject,
            category: .other,
            confidence: min(1.0, max(0.0, conf)),
            summary: subject,
            draftFacts: [],
            readableText: [],
            latencyMilliseconds: latencyMilliseconds,
            engineName: engineName
        )
    }
}

enum GemmaRuntimeGuard {
    static let minimumAvailableBytes: Int = 1_073_741_824 // 1 GB
    static let modelFilename = "gemma-4-E2B-it.litertlm"
    static let modelExtension = "litertlm"
    static let customBookmarkDefaultsKey = "sitevisit.gemma.customModelBookmark"
    static let customPathDefaultsKey = "sitevisit.gemma.customModelPath"
    static let modelDownloadURL = URL(
        string: "https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/resolve/main/gemma-4-E2B-it.litertlm"
    )!

    private static let lock = NSLock()
    private nonisolated(unsafe) static var activeSecurityScopedURL: URL?

    static func availableMemoryBytes() -> Int {
        Int(os_proc_available_memory())
    }

    static func hasEnoughMemory() -> Bool {
        availableMemoryBytes() >= minimumAvailableBytes
    }

    static func documentsModelURL() -> URL {
        let documents = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        return documents.appendingPathComponent(modelFilename)
    }

    static var hasCustomModelSelection: Bool {
        UserDefaults.standard.data(forKey: customBookmarkDefaultsKey) != nil
            || UserDefaults.standard.string(forKey: customPathDefaultsKey) != nil
    }

    static func setCustomModelURL(_ url: URL) throws {
        let didStart = url.startAccessingSecurityScopedResource()
        defer {
            if didStart {
                url.stopAccessingSecurityScopedResource()
            }
        }
        let bookmark = try url.bookmarkData(
            options: .minimalBookmark,
            includingResourceValuesForKeys: nil,
            relativeTo: nil
        )
        UserDefaults.standard.set(bookmark, forKey: customBookmarkDefaultsKey)
        UserDefaults.standard.set(url.path, forKey: customPathDefaultsKey)
    }

    static func clearCustomModelURL() {
        lock.lock()
        activeSecurityScopedURL?.stopAccessingSecurityScopedResource()
        activeSecurityScopedURL = nil
        lock.unlock()
        UserDefaults.standard.removeObject(forKey: customBookmarkDefaultsKey)
        UserDefaults.standard.removeObject(forKey: customPathDefaultsKey)
    }

    private static func resolveCustomModelURL() -> URL? {
        if let bookmarkData = UserDefaults.standard.data(forKey: customBookmarkDefaultsKey) {
            var isStale = false
            if let resolved = try? URL(
                resolvingBookmarkData: bookmarkData,
                options: [],
                relativeTo: nil,
                bookmarkDataIsStale: &isStale
            ) {
                if resolved.startAccessingSecurityScopedResource() {
                    lock.lock()
                    if activeSecurityScopedURL != resolved {
                        activeSecurityScopedURL?.stopAccessingSecurityScopedResource()
                        activeSecurityScopedURL = resolved
                    }
                    lock.unlock()
                }
                if FileManager.default.fileExists(atPath: resolved.path) {
                    if isStale, let refreshed = try? resolved.bookmarkData(
                        options: .minimalBookmark,
                        includingResourceValuesForKeys: nil,
                        relativeTo: nil
                    ) {
                        UserDefaults.standard.set(refreshed, forKey: customBookmarkDefaultsKey)
                    }
                    return resolved
                }
            }
        }
        if let path = UserDefaults.standard.string(forKey: customPathDefaultsKey),
           FileManager.default.fileExists(atPath: path) {
            return URL(fileURLWithPath: path)
        }
        return nil
    }

    static func locateModelURL() -> URL? {
        if let customURL = resolveCustomModelURL() {
            return customURL
        }
        let docURL = documentsModelURL()
        if FileManager.default.fileExists(atPath: docURL.path) {
            return docURL
        }
        if let bundled = Bundle.main.url(forResource: "gemma-4-E2B-it", withExtension: modelExtension) {
            return bundled
        }
        return autoSearchSandboxForModel()
    }

    /// Recursively scans the app's sandboxed Documents and Application Support folders for any `.litertlm` model file.
    static func autoSearchSandboxForModel() -> URL? {
        let fm = FileManager.default
        let searchRoots = [
            fm.urls(for: .documentDirectory, in: .userDomainMask).first,
            fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first,
        ].compactMap { $0 }

        var candidates: [(url: URL, size: Int64)] = []
        for root in searchRoots {
            guard let enumerator = fm.enumerator(
                at: root,
                includingPropertiesForKeys: [.isRegularFileKey, .fileSizeKey],
                options: [.skipsHiddenFiles]
            ) else { continue }
            for case let fileURL as URL in enumerator {
                guard fileURL.pathExtension.lowercased() == modelExtension else { continue }
                let values = try? fileURL.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
                guard values?.isRegularFile == true else { continue }
                let size = Int64(values?.fileSize ?? 0)
                candidates.append((fileURL, size))
            }
        }
        return candidates.max(by: { $0.size < $1.size })?.url
    }

    static func installedModelSizeBytes() -> Int64? {
        guard let url = locateModelURL(),
              let attrs = try? FileManager.default.attributesOfItem(atPath: url.path),
              let size = attrs[.size] as? NSNumber else {
            return nil
        }
        return size.int64Value
    }

    static var isCompiledWithLiteRTLM: Bool {
        #if canImport(LiteRTLM)
        return true
        #else
        return false
        #endif
    }

    static var canActivateGemma: Bool {
        isCompiledWithLiteRTLM && locateModelURL() != nil && hasEnoughMemory()
    }
}

@MainActor
@Observable
final class GemmaModelManager: NSObject {
    private(set) var isModelInstalled = false
    private(set) var modelSizeLabel: String = "Not installed"
    private(set) var modelLocationLabel: String = ""
    private(set) var hasCustomModelSelection = false
    private(set) var isDownloading = false
    private(set) var downloadProgress: Double = 0
    private(set) var statusMessage: String?
    private(set) var isWarmingUp = false
    private(set) var isEngineLoaded = false

    private var downloadSession: URLSession?
    private var downloadTask: URLSessionDownloadTask?

    override init() {
        super.init()
        refreshStatus()
    }

    func refreshStatus() {
        hasCustomModelSelection = GemmaRuntimeGuard.hasCustomModelSelection
        if let url = GemmaRuntimeGuard.locateModelURL(),
           let bytes = GemmaRuntimeGuard.installedModelSizeBytes(),
           bytes > 100_000_000 {
            isModelInstalled = true
            let gb = Double(bytes) / 1_073_741_824.0
            modelSizeLabel = String(format: "%.2f GB installed", gb)
            modelLocationLabel = url.lastPathComponent
        } else {
            isModelInstalled = false
            modelSizeLabel = "Not installed (2.58 GB)"
            modelLocationLabel = ""
        }
    }

    func selectCustomModelFile(_ url: URL) {
        do {
            try GemmaRuntimeGuard.setCustomModelURL(url)
            refreshStatus()
            if isModelInstalled {
                statusMessage = "Selected \(url.lastPathComponent)."
            } else {
                statusMessage = "Selected file is missing or smaller than 100 MB."
            }
        } catch {
            statusMessage = "Could not access selected file: \(error.localizedDescription)"
        }
    }

    func clearCustomModelFile() {
        GemmaRuntimeGuard.clearCustomModelURL()
        refreshStatus()
        statusMessage = "Cleared custom model path."
    }

    func rescanForModel() {
        refreshStatus()
        if isModelInstalled {
            statusMessage = "Found \(modelLocationLabel) (\(modelSizeLabel))."
        } else {
            statusMessage = "No .litertlm model found in app Documents or Bundle."
        }
    }

    func startDownload() {
        guard !isDownloading else { return }
        isDownloading = true
        downloadProgress = 0
        statusMessage = "Downloading Gemma 4 E2B (~2.58 GB)..."

        let session = URLSession(configuration: .default, delegate: self, delegateQueue: nil)
        downloadSession = session
        let task = session.downloadTask(with: GemmaRuntimeGuard.modelDownloadURL)
        downloadTask = task
        task.resume()
    }

    func cancelDownload() {
        downloadTask?.cancel()
        downloadTask = nil
        downloadSession?.invalidateAndCancel()
        downloadSession = nil
        isDownloading = false
        downloadProgress = 0
        statusMessage = "Download cancelled."
    }

    func warmUp(engine: GemmaLiteRTVisionEngine) async {
        guard !isWarmingUp else { return }
        isWarmingUp = true
        statusMessage = "Loading Gemma 4 E2B onto Metal GPU..."
        defer { isWarmingUp = false }

        do {
            try await engine.prepare()
            isEngineLoaded = true
            statusMessage = "Gemma 4 E2B loaded and ready on GPU."
        } catch {
            isEngineLoaded = false
            statusMessage = "Load failed: \(error.localizedDescription)"
        }
    }
}

extension GemmaModelManager: URLSessionDownloadDelegate {
    nonisolated func urlSession(
        _ session: URLSession,
        downloadTask: URLSessionDownloadTask,
        didWriteData bytesWritten: Int64,
        totalBytesWritten: Int64,
        totalBytesExpectedToWrite: Int64
    ) {
        let progress = totalBytesExpectedToWrite > 0
            ? Double(totalBytesWritten) / Double(totalBytesExpectedToWrite)
            : 0
        let downloadedMB = Double(totalBytesWritten) / 1_048_576.0
        Task { @MainActor [weak self] in
            self?.downloadProgress = progress
            self?.statusMessage = String(format: "Downloading %.0f MB (%.0f%%)...", downloadedMB, progress * 100)
        }
    }

    nonisolated func urlSession(
        _ session: URLSession,
        downloadTask: URLSessionDownloadTask,
        didFinishDownloadingTo location: URL
    ) {
        let dest = GemmaRuntimeGuard.documentsModelURL()
        do {
            let fm = FileManager.default
            if fm.fileExists(atPath: dest.path) {
                try fm.removeItem(at: dest)
            }
            try fm.moveItem(at: location, to: dest)
            Task { @MainActor [weak self] in
                self?.isDownloading = false
                self?.downloadProgress = 1.0
                self?.refreshStatus()
                self?.statusMessage = "Gemma 4 E2B installed! Tap Warm Up Model."
            }
        } catch {
            Task { @MainActor [weak self] in
                self?.isDownloading = false
                self?.statusMessage = "Could not save model: \(error.localizedDescription)"
            }
        }
    }

    nonisolated func urlSession(
        _ session: URLSession,
        task: URLSessionTask,
        didCompleteWithError error: Error?
    ) {
        guard let error else { return }
        Task { @MainActor [weak self] in
            self?.isDownloading = false
            self?.statusMessage = "Download failed: \(error.localizedDescription)"
        }
    }
}

#if canImport(LiteRTLM)
import LiteRTLM

actor GemmaLiteRTVisionEngine: OnDeviceVisionService {
    nonisolated let engineName = "Gemma 4 E2B (LiteRT-LM)"
    private var engine: Engine?
    private var prepareTask: Task<Void, Error>?
    private var isBusy = false

    private static let maxOutputTokens = 72
    private static let maxNumTokens = 512
    private static let visualTokenBudget: Int32 = 70
    private static let imageMaxDimension: CGFloat = 448

    nonisolated var isReady: Bool {
        GemmaRuntimeGuard.canActivateGemma
    }

    private func buildDynamicPrompt(pendingSlots: [ChecklistSlot]) -> String {
        let slotList: String
        if pendingSlots.isEmpty {
            slotList = "(none)"
        } else {
            slotList = pendingSlots.enumerated().map { idx, slot in
                "\(idx + 1). \(slot.title)"
            }.joined(separator: "\n")
        }

        return """
        Home energy site-visit photo classifier.
        Set site_evidence=true if the photo shows any building exterior, roof, wall, basement, room, electrical panel, meter, fuse, boiler, heating, pipes, heat pump, or wallbox. Set false only for unrelated objects (face, hand, keyboard).
        Slots:
        \(slotList)
        Reply ONE JSON object only, no markdown:
        {"site_evidence":true,"slot_num":0,"subject":"<2-4 words>","confidence":0.9,"facts":[{"key":"<k>","value":"<v>"}]}
        Max 2 short facts.
        """
    }

    func prepare() async throws {
        if engine != nil { return }
        if let existing = prepareTask {
            try await existing.value
            return
        }
        let task = Task<Void, Error> {
            let availMB = GemmaRuntimeGuard.availableMemoryBytes() / 1_048_576
            guard let modelURL = GemmaRuntimeGuard.locateModelURL() else {
                DebugLog.log("Gemma", "prepare skipped: model file not found in Documents or Bundle")
                return
            }
            guard GemmaRuntimeGuard.hasEnoughMemory() else {
                DebugLog.log("Gemma", "prepare skipped: low memory avail=\(availMB)MB < 1024MB")
                return
            }
            DebugLog.log("Gemma", "Initializing LiteRT-LM Engine (GPU + CPU vision) path=\(modelURL.lastPathComponent) avail=\(availMB)MB")
            let t0 = CFAbsoluteTimeGetCurrent()
            let cacheDir = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].path
            let config = try EngineConfig(
                modelPath: modelURL.path,
                backend: .gpu,
                visionBackend: .cpu(),
                maxNumTokens: Self.maxNumTokens,
                cacheDir: cacheDir
            )
            let created = Engine(engineConfig: config)
            try await created.initialize()
            self.engine = created
            let secs = CFAbsoluteTimeGetCurrent() - t0
            DebugLog.log("Gemma", "Engine initialized in \(String(format: "%.2f", secs))s (avail now=\(GemmaRuntimeGuard.availableMemoryBytes() / 1_048_576)MB)")
        }
        prepareTask = task
        defer { prepareTask = nil }
        try await task.value
    }

    func analyze(jpegData: Data, activeChecklist: AuditChecklist) async throws -> VisionRecognitionResult {
        guard !isBusy else {
            DebugLog.log("Gemma", "analyze skipped: busy")
            return .empty(engineName: engineName)
        }
        isBusy = true
        defer { isBusy = false }

        if engine == nil {
            try await prepare()
        }
        guard let engine else {
            DebugLog.log("Gemma", "analyze aborted: engine is nil after prepare()")
            return .empty(engineName: engineName)
        }

        let start = CFAbsoluteTimeGetCurrent()
        let preparedData = Self.downscaledJPEG(from: jpegData, maxDimension: Self.imageMaxDimension) ?? jpegData
        let tempURL = FileManager.default.temporaryDirectory
            .appendingPathComponent("gemma-\(UUID().uuidString).jpg")
        try preparedData.write(to: tempURL, options: .atomic)
        defer { try? FileManager.default.removeItem(at: tempURL) }

        let pendingSlots = activeChecklist.allSlots.filter {
            $0.kind == .photo && ($0.status == .pending || $0.status == .retakeNeeded)
        }
        let dynamicPrompt = buildDynamicPrompt(pendingSlots: pendingSlots)
        DebugLog.log("Gemma", "Sending frame (\(preparedData.count / 1024)KB), pendingSlots=\(pendingSlots.map(\.id).joined(separator: ","))")
        let convConfig = ConversationConfig(
            samplerConfig: try? SamplerConfig(topK: 1, topP: 1.0, temperature: 0.0),
            thinkingConfig: ThinkingConfig(enableThinking: false, thinkingTokenBudget: 0),
            visualTokenBudget: Self.visualTokenBudget
        )
        let conversation = try await engine.createConversation(with: convConfig)
        let message = Message(contents: [.imageFile(tempURL.path), .text(dynamicPrompt)])
        let reply = try await conversation.sendMessage(message, maxOutputTokens: Self.maxOutputTokens)
        let elapsed = Int((CFAbsoluteTimeGetCurrent() - start) * 1000)
        let rawText = reply.toString
        // Only the length is logged: the raw reply can contain OCR'd meter numbers.
        DebugLog.log("Gemma", "Reply in \(elapsed)ms, \(rawText.count) chars")

        let parsed = GemmaResponseParser.parse(
            rawOutput: rawText,
            pendingSlots: pendingSlots,
            engineName: engineName,
            latencyMilliseconds: elapsed
        )
        DebugLog.log("Gemma", "Parsed evidence=\(parsed.isSiteEvidence) slot=\(parsed.matchedSlotId ?? "none") subject=\(parsed.dynamicSubject ?? "-") conf=\(String(format: "%.2f", parsed.confidence)) facts=\(parsed.draftFacts.count)")
        return parsed
    }

    private static func downscaledJPEG(from data: Data, maxDimension: CGFloat) -> Data? {
        guard let image = UIImage(data: data) else { return nil }
        let longest = max(image.size.width, image.size.height)
        let scale = longest > maxDimension ? maxDimension / longest : 1.0
        let target = CGSize(width: (image.size.width * scale).rounded(), height: (image.size.height * scale).rounded())
        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1
        let resized = UIGraphicsImageRenderer(size: target, format: format).image { _ in
            image.draw(in: CGRect(origin: .zero, size: target))
        }
        return resized.jpegData(compressionQuality: 0.85)
    }
}
#else
final class GemmaLiteRTVisionEngine: OnDeviceVisionService, @unchecked Sendable {
    let engineName = "Gemma 4 E2B (Unavailable)"
    var isReady: Bool { false }

    func prepare() async throws {}

    func analyze(jpegData: Data, activeChecklist: AuditChecklist) async throws -> VisionRecognitionResult {
        .empty(engineName: engineName)
    }
}
#endif
