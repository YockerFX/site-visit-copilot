import Foundation

enum SyncBatchEncoder {
    static func buildBatch(
        clientBatchId: String = UUID().uuidString,
        checklist: AuditChecklist,
        photos: [CapturedPhoto],
        audioNotes: [AudioNote],
        draftFacts: [OnDeviceDraftFact],
        now: Date = Date()
    ) -> SyncBatchDTO {
        let formatter = ISO8601DateFormatter()
        let defaultTimestamp = formatter.string(from: now)

        var answers: [SyncAnswerDTO] = []
        for slot in checklist.allSlots {
            if let numeric = slot.numericAnswer {
                answers.append(
                    SyncAnswerDTO(
                        client_id: "ans-\(slot.id)",
                        slot_id: slot.id,
                        value: .number(numeric),
                        captured_at: defaultTimestamp
                    )
                )
            } else if let choice = slot.selectedChoice {
                let typedValue: TypedJSONValue
                switch choice.lowercased() {
                case "yes", "true": typedValue = .bool(true)
                case "no", "false": typedValue = .bool(false)
                default: typedValue = .string(choice)
                }
                answers.append(
                    SyncAnswerDTO(
                        client_id: "ans-\(slot.id)",
                        slot_id: slot.id,
                        value: typedValue,
                        captured_at: defaultTimestamp
                    )
                )
            } else if let text = slot.textAnswer?.trimmingCharacters(in: .whitespacesAndNewlines), !text.isEmpty {
                answers.append(
                    SyncAnswerDTO(
                        client_id: "ans-\(slot.id)",
                        slot_id: slot.id,
                        value: .string(text),
                        captured_at: defaultTimestamp
                    )
                )
            }
        }

        let photoDTOs = photos.map { photo in
            SyncPhotoDTO(
                client_id: photo.id,
                slot_id: photo.slotId,
                filename: URL(fileURLWithPath: photo.localFilePath).lastPathComponent,
                captured_at: formatter.string(from: photo.capturedAt),
                sharpness: photo.sharpnessScore,
                quality_issues: [],
                description: photo.description
            )
        }

        let audioDTOs = audioNotes.map { note in
            SyncAudioDTO(
                client_id: note.id,
                zone_id: note.zoneId,
                filename: URL(fileURLWithPath: note.localFilePath).lastPathComponent,
                duration_s: note.durationSeconds,
                captured_at: formatter.string(from: note.capturedAt),
                transcript: note.transcriptPreview
            )
        }

        let draftFactDTOs = draftFacts.map { fact in
            SyncDraftFactDTO(
                key: fact.key,
                value: fact.value,
                confidence: fact.confidence,
                source: "on_device",
                validated: false,
                source_photo_id: fact.sourcePhotoId
            )
        }

        return SyncBatchDTO(
            client_batch_id: clientBatchId,
            answers: answers,
            photos: photoDTOs,
            audio: audioDTOs,
            draft_facts: draftFactDTOs
        )
    }
}
