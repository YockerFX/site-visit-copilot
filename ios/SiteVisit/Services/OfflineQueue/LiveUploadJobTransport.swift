import Foundation

enum LiveUploadJobTransport {
    static let authFailureMessage = "Check API token in Settings"

    static func makeMockTransport() -> UploadJobTransport {
        { _ in .acknowledged }
    }

    static func makeLiveTransport(
        apiClient: APIClient,
        store: LocalStorageStore,
        transcriptionServiceProvider: @escaping @Sendable () async -> VoiceTranscriptionService,
        voiceLanguageProvider: @escaping @Sendable () async -> VoiceLanguage,
        isMockModeProvider: @escaping @Sendable () async -> Bool = { false }
    ) -> UploadJobTransport {
        { job in
            if await isMockModeProvider() {
                return .acknowledged
            }

            switch job.kind {
            case .photo:
                return await uploadPhotoJob(job, apiClient: apiClient, store: store)
            case .audio:
                return await transcribeAudioJob(
                    job,
                    store: store,
                    transcriptionServiceProvider: transcriptionServiceProvider,
                    voiceLanguageProvider: voiceLanguageProvider
                )
            }
        }
    }

    private static func uploadPhotoJob(
        _ job: PendingUploadJob,
        apiClient: APIClient,
        store: LocalStorageStore
    ) async -> UploadJobOutcome {
        let mediaDir = await store.mediaDir
        let fileURL = job.resolvedFileURL(mediaDir: mediaDir)

        let jpegData: Data
        do {
            jpegData = try Data(contentsOf: fileURL)
        } catch {
            return .permanentFailure(reason: "Local photo file missing")
        }

        do {
            let statusCode = try await apiClient.uploadPhotoMultipart(
                visitId: job.visitId,
                jpegData: jpegData,
                filename: job.filename,
                hintPartId: job.slotId,
                idempotencyKey: job.id
            )
            if (200...299).contains(statusCode) {
                return .acknowledged
            }
            return classifyHTTPStatus(statusCode, body: "")
        } catch APIClientError.httpStatus(let code, let body) {
            return classifyHTTPStatus(code, body: body)
        } catch APIClientError.payloadTooLarge {
            return .permanentFailure(reason: "Photo exceeds 15 MB limit")
        } catch APIClientError.invalidResponse {
            return .retryableFailure(reason: "Invalid server response")
        } catch {
            return .retryableFailure(reason: error.localizedDescription)
        }
    }

    private static func transcribeAudioJob(
        _ job: PendingUploadJob,
        store: LocalStorageStore,
        transcriptionServiceProvider: @escaping @Sendable () async -> VoiceTranscriptionService,
        voiceLanguageProvider: @escaping @Sendable () async -> VoiceLanguage
    ) async -> UploadJobOutcome {
        let existingSnapshot = await store.loadSession(visitId: job.visitId)
        if let existingNote = existingSnapshot?.audioNotes.first(where: { $0.id == job.id }),
           let transcript = existingNote.transcriptPreview?.trimmingCharacters(in: .whitespacesAndNewlines),
           !transcript.isEmpty {
            return .acknowledged
        }

        let mediaDir = await store.mediaDir
        let fileURL = job.resolvedFileURL(mediaDir: mediaDir)
        guard FileManager.default.fileExists(atPath: fileURL.path) else {
            return .permanentFailure(reason: "Local audio file missing")
        }

        do {
            let service = await transcriptionServiceProvider()
            let language = await voiceLanguageProvider()
            let result = try await service.transcribe(
                wavURL: fileURL,
                language: language.rawValue,
                speaker: "consultant"
            )
            let trimmedText = result.text.trimmingCharacters(in: .whitespacesAndNewlines)

            var updatedSnapshot = existingSnapshot ?? AuditSessionSnapshot(
                visitId: job.visitId,
                capturedPhotos: [],
                audioNotes: [],
                draftFacts: []
            )

            if let noteIndex = updatedSnapshot.audioNotes.firstIndex(where: { $0.id == job.id }) {
                updatedSnapshot.audioNotes[noteIndex].transcriptPreview = trimmedText.isEmpty ? nil : trimmedText
                updatedSnapshot.audioNotes[noteIndex].transcriptSegments = result.segments
                updatedSnapshot.audioNotes[noteIndex].syncState = .synced
            } else {
                updatedSnapshot.audioNotes.append(
                    AudioNote(
                        id: job.id,
                        visitId: job.visitId,
                        zoneId: job.zoneId,
                        slotId: job.slotId,
                        localFilePath: fileURL.path,
                        durationSeconds: 0,
                        capturedAt: job.createdAt,
                        transcriptPreview: trimmedText.isEmpty ? nil : trimmedText,
                        transcriptSegments: result.segments,
                        syncState: .synced
                    )
                )
            }

            try await store.saveSession(updatedSnapshot)
            return .acknowledged
        } catch let voiceError as VoiceServiceError {
            return classifyVoiceError(voiceError)
        } catch APIClientError.httpStatus(let code, let body) {
            return classifyHTTPStatus(code, body: body)
        } catch {
            return .retryableFailure(reason: error.localizedDescription)
        }
    }

    static func classifyHTTPStatus(_ code: Int, body: String) -> UploadJobOutcome {
        switch code {
        case 200...299:
            return .acknowledged
        case 401:
            // The session ended. The job is kept and retried after the next sign-in.
            return .awaitingSignIn
        case 403:
            return .permanentFailure(reason: authFailureMessage)
        case 408:
            return .retryableFailure(reason: "Request timed out (HTTP 408)")
        case 429:
            return .retryableFailure(reason: "Upload limit reached (HTTP 429)")
        case 400...499:
            let trimmed = body.trimmingCharacters(in: .whitespacesAndNewlines)
            let reason = trimmed.isEmpty ? "Request rejected (HTTP \(code))" : "HTTP \(code): \(trimmed)"
            return .permanentFailure(reason: reason)
        case 500...599:
            return .retryableFailure(reason: "Server error (HTTP \(code))")
        default:
            return .retryableFailure(reason: "HTTP \(code)")
        }
    }

    static func classifyVoiceError(_ error: VoiceServiceError) -> UploadJobOutcome {
        switch error {
        case .missingAPIToken, .unauthorized:
            return .awaitingSignIn
        case .badRequest(let message):
            return .permanentFailure(reason: message)
        case .payloadTooLarge:
            return .permanentFailure(reason: "Audio upload exceeds 15 MB limit")
        case .invalidBaseURL(let url):
            return .permanentFailure(reason: "Invalid voice server URL: \(url)")
        case .serverNotConfigured(let detail):
            return .retryableFailure(reason: "Voice server not configured: \(detail)")
        case .upstreamFailure(let detail):
            return .retryableFailure(reason: "Voice upstream error: \(detail)")
        case .transportFailure(let message):
            return .retryableFailure(reason: message)
        case .decodingFailure(let message):
            return .retryableFailure(reason: message)
        }
    }
}
