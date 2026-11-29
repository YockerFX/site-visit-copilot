import Foundation

enum ChecklistAdapter {
    static func mapPacket(_ dto: VisitPacketDTO, fetchedAt: Date = Date()) -> AuditChecklist {
        let jobTypes = VisitAdapter.mapJobTypes(dto.job_types)
        let zones = dto.form.zones.enumerated().map { index, zoneDTO in
            ChecklistZone(
                id: zoneDTO.id,
                title: zoneDTO.title,
                order: zoneDTO.order ?? index,
                slots: zoneDTO.slots.map { slotDTO in
                    let kind = mapSlotKind(slotDTO.kind)
                    let category = slotDTO.target_category.flatMap(EquipmentCategory.init(rawValue:))
                        ?? inferEquipmentCategory(slotId: slotDTO.id, title: slotDTO.title)
                    return ChecklistSlot(
                        id: slotDTO.id,
                        zoneId: zoneDTO.id,
                        title: slotDTO.title,
                        prompt: slotDTO.prompt ?? slotDTO.title,
                        hint: slotDTO.hint,
                        kind: kind,
                        required: slotDTO.required ?? true,
                        targetCategory: kind == .photo ? category : nil,
                        factKeys: slotDTO.fact_keys ?? [],
                        choices: slotDTO.choices ?? [],
                        unit: slotDTO.unit,
                        status: .pending,
                        capturedPhotoIds: [],
                        textAnswer: nil,
                        selectedChoice: nil,
                        numericAnswer: nil,
                        skipReason: nil
                    )
                }
            )
        }.sorted { $0.order < $1.order }

        return AuditChecklist(
            id: dto.checklist_id ?? "packet-\(dto.visit_id)",
            visitId: dto.visit_id,
            jobTypes: jobTypes.isEmpty ? [.pv] : jobTypes,
            templateName: dto.template_name ?? "Site Visit Checklist",
            fetchedAt: fetchedAt,
            zones: zones
        )
    }

    static func mapChecklistY(_ dto: ChecklistYDTO, fetchedAt: Date = Date()) -> AuditChecklist {
        let jobTypes = VisitAdapter.mapJobTypes(dto.intake?.project_scope)
        let zones: [ChecklistZone] = (dto.blocks ?? []).enumerated().compactMap { index, block in
            if block.visible == false { return nil }
            var slots: [ChecklistSlot] = []

            for segment in block.segments ?? [] {
                if segment.visible == false { continue }
                for item in segment.items ?? [] {
                    if item.visible == false { continue }
                    let rawType = (item.item_type ?? item.kind ?? "").lowercased()
                    // Skip display-only Title / Description banners — keep the checklist clean & actionable.
                    if rawType == "title" || rawType == "description" {
                        continue
                    }

                    // Expand multi-part Image items into individual scannable photo slots with real Reonic part UUIDs.
                    if (rawType == "image" || rawType == "photo"), let parts = item.parts, !parts.isEmpty {
                        for part in parts {
                            let partEvidence = part.provenance?.first ?? item.provenance?.first
                            let attachments = part.attachment_ids ?? []
                            let partReasons = part.review_reasons ?? item.review_reasons ?? []
                            let partStatus = mapSlotStatus(
                                part.status ?? item.status,
                                reviewReasons: partReasons,
                                hasPhotos: !attachments.isEmpty
                            )
                            let category = inferEquipmentCategory(slotId: part.part_id, title: "\(item.title) \(part.label)")
                            slots.append(
                                ChecklistSlot(
                                    id: part.part_id,
                                    zoneId: block.block_id,
                                    title: part.label,
                                    prompt: item.description?.isEmpty == false ? (item.description ?? item.title) : item.title,
                                    hint: item.hint,
                                    kind: .photo,
                                    required: part.required ?? item.required ?? false,
                                    targetCategory: category,
                                    factKeys: item.canonical_key.map { [$0] } ?? [],
                                    choices: [],
                                    unit: nil,
                                    status: partStatus,
                                    capturedPhotoIds: [],
                                    textAnswer: nil,
                                    selectedChoice: nil,
                                    numericAnswer: nil,
                                    skipReason: nil,
                                    itemId: item.item_id,
                                    partId: part.part_id,
                                    choicePartIds: [:],
                                    itemRevision: item.item_revision ?? 1,
                                    evidenceSummary: formatEvidence(partEvidence),
                                    evidencePhotoId: attachments.first ?? partEvidence?.photo_id,
                                    evidenceSourceType: partEvidence?.source_type,
                                    confidence: part.confidence ?? item.confidence,
                                    reviewReasons: partReasons,
                                    lockedByUser: item.locked_by_user ?? false,
                                    remoteAttachmentIds: attachments
                                )
                            )
                        }
                        continue
                    }

                    let slotId = item.slot_id ?? item.item_id
                    let kind = mapSlotKind(item.item_type ?? item.kind)
                    let category = inferEquipmentCategory(slotId: slotId, title: item.title)
                    let parts = item.parts ?? []
                    let choices: [String]
                    var choicePartIds: [String: String] = [:]
                    if !parts.isEmpty && kind == .choice {
                        choices = parts.map(\.label)
                        for p in parts {
                            choicePartIds[p.label] = p.part_id
                        }
                    } else {
                        choices = item.choices ?? []
                    }

                    var selectedChoice: String?
                    if let selectedPartId = item.selected_part_id {
                        selectedChoice = parts.first(where: { $0.part_id == selectedPartId })?.label
                    } else if rawType == "checkbox" {
                        let checkedLabels = parts.filter { $0.checked == true }.map(\.label)
                        if !checkedLabels.isEmpty {
                            selectedChoice = checkedLabels.joined(separator: ", ")
                        }
                    }

                    let firstEvidence = item.provenance?.first
                    let reasons = item.review_reasons ?? []
                    let status = mapSlotStatus(
                        item.status,
                        reviewReasons: reasons,
                        hasPhotos: false
                    )

                    slots.append(
                        ChecklistSlot(
                            id: slotId,
                            zoneId: block.block_id,
                            title: item.title,
                            prompt: (item.description?.isEmpty == false ? item.description : item.prompt) ?? item.title,
                            hint: item.hint,
                            kind: kind,
                            required: item.required ?? false,
                            targetCategory: kind == .photo ? category : nil,
                            factKeys: item.canonical_key.map { [$0] } ?? [],
                            choices: choices,
                            unit: item.unit,
                            status: status,
                            capturedPhotoIds: [],
                            textAnswer: item.text_value,
                            selectedChoice: selectedChoice,
                            numericAnswer: nil,
                            skipReason: status == .skipped ? "Not applicable" : nil,
                            itemId: item.item_id,
                            partId: item.selected_part_id ?? parts.first?.part_id,
                            choicePartIds: choicePartIds,
                            itemRevision: item.item_revision ?? 1,
                            evidenceSummary: formatEvidence(firstEvidence),
                            evidencePhotoId: firstEvidence?.photo_id,
                            evidenceSourceType: firstEvidence?.source_type,
                            confidence: item.confidence,
                            reviewReasons: reasons,
                            lockedByUser: item.locked_by_user ?? false,
                            remoteAttachmentIds: []
                        )
                    )
                }
            }

            guard !slots.isEmpty else { return nil }
            return ChecklistZone(
                id: block.block_id,
                title: block.title,
                order: block.order ?? index,
                slots: slots
            )
        }.sorted { $0.order < $1.order }

        return AuditChecklist(
            id: dto.checklist_id ?? "checklist-\(dto.visit_id)",
            visitId: dto.visit_id,
            jobTypes: jobTypes.isEmpty ? [.pv] : jobTypes,
            templateName: dto.summary?.template_name ?? dto.summary?.title ?? "Technical Visit Checklist",
            fetchedAt: fetchedAt,
            zones: zones
        )
    }

    static func inferEquipmentCategory(slotId: String, title: String) -> EquipmentCategory {
        let signal = "\(slotId) \(title)".lowercased()
        if signal.contains("main_fuse") || signal.contains("fuse_label") || signal.contains("nh00") {
            return .mainFuseLabel
        }
        if signal.contains("hak") || signal.contains("house_connection") || signal.contains("service connection") || signal.contains("hausanschluss") {
            return .houseConnectionBox
        }
        if signal.contains("meter") || signal.contains("zähler") || signal.contains("zaehler") {
            return .meterCabinet
        }
        if signal.contains("roof_edge") || signal.contains("roof_closeup") || signal.contains("roof tile") || signal.contains("asbestos") {
            return .roofCloseUp
        }
        if signal.contains("roof") || signal.contains("dach") || signal.contains("scaffolding") {
            return .roofOverview
        }
        if signal.contains("nameplate") || signal.contains("typenschild") {
            return .heaterNameplate
        }
        if signal.contains("outdoor") || signal.contains("hp_outdoor") || signal.contains("surroundings") || signal.contains("außen") {
            return .outdoorUnitLocation
        }
        if signal.contains("heat_pump") || signal.contains("heat pump") || signal.contains("wärmepumpe") {
            return .heatPump
        }
        if signal.contains("heating") || signal.contains("boiler") || signal.contains("heizung") {
            return .heatingSystem
        }
        return .other
    }

    private static func formatEvidence(_ badge: ProvenanceBadgeDTO?) -> String? {
        guard let badge else { return nil }
        if let quote = badge.quote?.trimmingCharacters(in: .whitespacesAndNewlines), !quote.isEmpty {
            return "\"\(quote)\""
        }
        if !badge.label.isEmpty {
            return badge.label
        }
        return nil
    }

    private static func mapSlotKind(_ raw: String?) -> SlotKind {
        switch raw?.lowercased() {
        case "photo", "image": return .photo
        case "choice", "single_choice", "select", "bool", "boolean", "radio", "checkbox": return .choice
        case "number", "numeric", "integer", "float": return .number
        case "audio", "voice": return .audio
        case "freetext", "text", "note", "signature": return .freetext
        default: return .freetext
        }
    }

    private static func mapSlotStatus(
        _ raw: String?,
        reviewReasons: [String] = [],
        hasPhotos: Bool = false
    ) -> SlotStatus {
        let hasRetake = reviewReasons.contains {
            let low = $0.lowercased()
            return low.contains("retake") || low.contains("door_closed")
        }
        if hasRetake { return .retakeNeeded }

        switch raw?.lowercased() {
        case "filled", "verified": return .verified
        case "captured", "answered", "done": return .captured
        case "needs_human": return hasPhotos ? .captured : .pending
        case "skipped", "not_applicable": return .skipped
        case "retake", "retake_needed": return .retakeNeeded
        default: return hasPhotos ? .captured : .pending
        }
    }
}
