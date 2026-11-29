import Foundation
import Observation

enum ChecklistStatusFilter: String, CaseIterable, Identifiable {
    case all = "All"
    case filled = "Done"
    case open = "Open"

    var id: Self { self }
}

@MainActor
@Observable
final class VisitWorkspaceViewModel {
    let config: AppConfig

    private let recorder = VoiceNoteRecorder()
    private let liveClient = LiveVoiceStreamClient()
    private let audioPlayer = CopilotAudioPlayer()

    var visit: ChecklistVisit?
    var availableVisits: [VisitListEntry] = []
    var availableTemplates: [TemplateSummary] = []

    var selectedBlockName: String? = nil
    var statusFilter: ChecklistStatusFilter = .all

    var isLoading = false
    var isUploadingVoice = false
    var isRecording = false
    var isLiveStreaming = false
    var isSpeaking = false

    var audioLevel: Float = 0
    var livePartialText = ""
    var lastTranscript = ""
    var lastCopilotReply = ""
    var lastUpdatedItemIds: Set<String> = []
    var lastEngineInfo = ""
    var healthStatus: String?
    var errorMessage: String?

    private var lastReplyAudioData: Data?
    private var hasBootstrapped = false

    init(config: AppConfig) {
        self.config = config

        recorder.onLevelUpdate = { [weak self] level in
            self?.audioLevel = level
        }
        liveClient.onLevelUpdate = { [weak self] level in
            self?.audioLevel = level
        }
        audioPlayer.onPlayingChanged = { [weak self] playing in
            self?.isSpeaking = playing
        }
        liveClient.onEvent = { [weak self] event in
            Task { @MainActor [weak self] in
                await self?.handleLiveEvent(event)
            }
        }
    }

    func bootstrapIfNeeded() async {
        guard !hasBootstrapped else { return }
        hasBootstrapped = true
        await refreshWorkspace(createDefaultIfMissing: true)
    }

    func refreshWorkspace(createDefaultIfMissing: Bool = false) async {
        errorMessage = nil
        isLoading = true
        defer { isLoading = false }

        do {
            let api = try config.makeCopilotAPIClient()
            let health = try await api.checkHealth()
            let engine = health.voiceEngine ?? "gradium-sdk"
            healthStatus = health.ok ? "Backend OK (\(engine))" : "Backend not ready"

            guard config.hasToken else {
                errorMessage = "API token missing: set it in Settings, then tap Test."
                return
            }

            async let templatesTask = api.listTemplates()
            async let visitsTask = api.listVisits()
            availableTemplates = try await templatesTask
            availableVisits = try await visitsTask

            if let currentId = visit?.visitId {
                visit = try await api.getVisit(visitId: currentId)
            } else if let existingDemo = availableVisits.first(where: { $0.visitId == "demo-lindenweg" }) {
                visit = try await api.getVisit(visitId: existingDemo.visitId)
            } else if let first = availableVisits.first {
                visit = try await api.getVisit(visitId: first.visitId)
            } else if createDefaultIfMissing {
                let created = try await api.createVisit(
                    visitId: "demo-lindenweg",
                    templateId: config.selectedTemplateId
                )
                visit = created
                availableVisits = try await api.listVisits()
            }
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func testConnection() async {
        errorMessage = nil
        isLoading = true
        defer { isLoading = false }
        do {
            let api = try config.makeCopilotAPIClient()
            let health = try await api.checkHealth()
            let templates = config.hasToken ? try await api.listTemplates() : []
            availableTemplates = templates
            let countLabel = config.hasToken ? "\(templates.count) templates" : "Missing token"
            healthStatus = "Connected • \(health.voiceEngine ?? "gradium") • \(countLabel)"
        } catch {
            healthStatus = nil
            errorMessage = error.localizedDescription
        }
    }

    func selectVisit(id: String) async {
        errorMessage = nil
        isLoading = true
        defer { isLoading = false }
        do {
            let api = try config.makeCopilotAPIClient()
            visit = try await api.getVisit(visitId: id)
            selectedBlockName = nil
            lastUpdatedItemIds = []
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func createVisit(visitId: String?, templateId: String, blocks: [String]? = nil) async -> Bool {
        errorMessage = nil
        isLoading = true
        defer { isLoading = false }
        do {
            let api = try config.makeCopilotAPIClient()
            let cleanedId = visitId?.trimmingCharacters(in: .whitespacesAndNewlines)
            let created = try await api.createVisit(
                visitId: (cleanedId?.isEmpty == false ? cleanedId : nil),
                templateId: templateId,
                blocks: blocks
            )
            visit = created
            selectedBlockName = nil
            lastUpdatedItemIds = []
            lastTranscript = ""
            lastCopilotReply = ""
            availableVisits = try await api.listVisits()
            return true
        } catch {
            errorMessage = error.localizedDescription
            return false
        }
    }

    func togglePushToTalk() async {
        errorMessage = nil
        if isLiveStreaming {
            stopLiveVoice()
        }

        if isRecording {
            isRecording = false
            isUploadingVoice = true
            liveClient.stop()
            return
        }

        guard let activeVisit = visit else {
            errorMessage = "No active visit loaded. Create a visit first."
            return
        }
        guard config.hasToken else {
            errorMessage = "API token missing: set it in Settings -> Test Panel."
            return
        }

        audioPlayer.stop()
        livePartialText = ""
        do {
            let base = try AppConfig.resolveBaseURL(config.effectiveVoiceBackendURL)
            let wsURL = try AppConfig.resolveWebSocketURL(base: base, path: "/api/voice/live")
            let token = (config.currentAPIToken() ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            try await liveClient.start(
                wsURL: wsURL,
                apiToken: token,
                visitId: activeVisit.visitId,
                language: config.language,
                speakReplies: config.speakReplies,
                autoVad: false
            )
            isRecording = true
        } catch {
            isRecording = false
            errorMessage = error.localizedDescription
        }
    }

    private func uploadRecordedVoiceNote(_ wavData: Data) async {
        guard let activeVisit = visit else { return }
        isUploadingVoice = true
        defer { isUploadingVoice = false }

        do {
            let api = try config.makeCopilotAPIClient()
            let res = try await api.uploadVoiceNote(
                visitId: activeVisit.visitId,
                wavData: wavData,
                language: config.language,
                speaker: "consultant",
                sampleRate: 24_000
            )
            visit = res.autofill.visit
            lastTranscript = res.transcriptText
            lastCopilotReply = res.copilotReply
            lastUpdatedItemIds = Set(res.autofill.updatedItemIds)
            lastEngineInfo = "\(res.voiceEngine) + \(res.autofill.engine)"

            Task { [weak self] in await self?.refreshAvailableVisits(using: api) }

            if config.speakReplies && !res.copilotReply.isEmpty {
                await speakText(res.copilotReply)
            }
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func toggleLiveVoice() async {
        errorMessage = nil
        if isRecording {
            liveClient.forceClose()
            isRecording = false
        }

        if isLiveStreaming {
            stopLiveVoice()
            return
        }

        guard let activeVisit = visit else {
            errorMessage = "No active visit loaded."
            return
        }
        guard config.hasToken else {
            errorMessage = "API token missing: set it in Settings -> Test Panel."
            return
        }

        audioPlayer.stop()
        livePartialText = ""
        do {
            let base = try AppConfig.resolveBaseURL(config.effectiveVoiceBackendURL)
            let wsURL = try AppConfig.resolveWebSocketURL(base: base, path: "/api/voice/live")
            let token = (config.currentAPIToken() ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            try await liveClient.start(
                wsURL: wsURL,
                apiToken: token,
                visitId: activeVisit.visitId,
                language: config.language,
                speakReplies: config.speakReplies
            )
            isLiveStreaming = true
        } catch {
            isLiveStreaming = false
            errorMessage = error.localizedDescription
        }
    }

    func commitLiveTurn() {
        liveClient.commitTurn()
    }

    func stopLiveVoice() {
        liveClient.stop()
        isLiveStreaming = false
        livePartialText = ""
    }

    private func handleLiveEvent(_ event: LiveVoiceEvent) async {
        switch event {
        case .ready(let engine, let residency, _):
            lastEngineInfo = "Live \(engine) (\(residency))"
        case .partial(let chunk):
            livePartialText = livePartialText.isEmpty ? chunk : "\(livePartialText) \(chunk)"
        case .transcript(let full):
            lastTranscript = full
            livePartialText = ""
        case .checklistUpdate(let update):
            lastUpdatedItemIds = Set(update.updatedItemIds)
            lastEngineInfo = "Streaming STT + \(update.engine)"
            isUploadingVoice = false
            do {
                let api = try config.makeCopilotAPIClient()
                visit = try await api.getVisit(visitId: update.visitId)
                Task { [weak self] in await self?.refreshAvailableVisits(using: api) }
            } catch {
                errorMessage = "Could not refresh the visit: \(error.localizedDescription)"
            }
        case .replyText(let reply):
            lastCopilotReply = reply
        case .replyAudio(let wavData):
            lastReplyAudioData = wavData
            do {
                try audioPlayer.play(wavData: wavData, keepRecordingSession: isLiveStreaming)
            } catch {
                errorMessage = "Audio playback failed: \(error.localizedDescription)"
            }
        case .ttsWarning(let detail):
            errorMessage = detail
        case .error(let detail):
            errorMessage = detail
            isLiveStreaming = false
            isRecording = false
            isUploadingVoice = false
            liveClient.forceClose()
        case .endOfStream:
            isLiveStreaming = false
            isRecording = false
            isUploadingVoice = false
            livePartialText = ""
        }
    }

    func sendTextUtterance(_ text: String) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        guard let activeVisit = visit else {
            errorMessage = "No active visit loaded."
            return
        }
        errorMessage = nil
        isUploadingVoice = true
        defer { isUploadingVoice = false }

        do {
            let api = try config.makeCopilotAPIClient()
            let res = try await api.autofillTranscript(
                visitId: activeVisit.visitId,
                text: trimmed,
                speaker: "consultant"
            )
            visit = res.visit
            lastTranscript = trimmed
            lastUpdatedItemIds = Set(res.updatedItemIds)
            lastEngineInfo = "Transcript + \(res.engine)"
            let count = res.updatedItemIds.count
            let nextMissing = res.missingRequiredTitles.first
            let reply: String
            if let nextMissing {
                reply = count > 0
                    ? "Got it, \(count) fields saved. Next up: \(nextMissing)."
                    : "Got it, noted. Next up: \(nextMissing)."
            } else {
                reply = "Got it, \(count) fields saved. All required fields complete."
            }
            lastCopilotReply = reply
            isUploadingVoice = false

            Task { [weak self] in await self?.refreshAvailableVisits(using: api) }

            if config.speakReplies {
                await speakText(reply)
            }
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func refreshAvailableVisits(using api: SiteVisitAPI) async {
        do {
            availableVisits = try await api.listVisits()
        } catch {
            errorMessage = "Could not refresh the visit list: \(error.localizedDescription)"
        }
    }

    /// Returns the error shown to the user, or nil when playback started.
    @discardableResult
    func speakText(_ text: String) async -> String? {
        do {
            let api = try config.makeCopilotAPIClient()
            let wav = try await api.speak(text: text, language: config.language)
            lastReplyAudioData = wav
            try audioPlayer.play(wavData: wav)
            return nil
        } catch {
            let message = "Text-to-speech failed: \(error.localizedDescription)"
            errorMessage = message
            return message
        }
    }

    func replayLastReply() async {
        if let wav = lastReplyAudioData {
            try? audioPlayer.play(wavData: wav)
            return
        }
        if !lastCopilotReply.isEmpty {
            await speakText(lastCopilotReply)
        }
    }

    func selectRadioPart(itemId: String, partId: String) async {
        guard let activeVisit = visit else { return }
        errorMessage = nil
        do {
            let api = try config.makeCopilotAPIClient()
            visit = try await api.patchItem(
                visitId: activeVisit.visitId,
                itemId: itemId,
                selectedPartId: partId
            )
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func toggleCheckboxPart(itemId: String, partId: String) async {
        guard let activeVisit = visit,
              let current = activeVisit.items[itemId]
        else { return }
        var next = current.selectedPartIds
        if let idx = next.firstIndex(of: partId) {
            next.remove(at: idx)
        } else {
            next.append(partId)
        }
        errorMessage = nil
        do {
            let api = try config.makeCopilotAPIClient()
            visit = try await api.patchItem(
                visitId: activeVisit.visitId,
                itemId: itemId,
                selectedPartIds: next
            )
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func saveFreetext(itemId: String, text: String) async {
        guard let activeVisit = visit else { return }
        errorMessage = nil
        do {
            let api = try config.makeCopilotAPIClient()
            visit = try await api.patchItem(
                visitId: activeVisit.visitId,
                itemId: itemId,
                textValue: text
            )
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func unlockItem(itemId: String) async {
        guard let activeVisit = visit else { return }
        errorMessage = nil
        do {
            let api = try config.makeCopilotAPIClient()
            visit = try await api.patchItem(
                visitId: activeVisit.visitId,
                itemId: itemId,
                unlock: true
            )
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    var filteredBlocks: [BlockDef] {
        guard let visit else { return [] }
        let blocks = visit.template.blocks.filter { block in
            selectedBlockName == nil || block.name == selectedBlockName
        }
        return blocks
    }

    func matchesStatusFilter(_ state: ItemState) -> Bool {
        switch statusFilter {
        case .all:
            return true
        case .filled:
            return state.status == "filled"
        case .open:
            return state.status != "filled"
        }
    }
}
