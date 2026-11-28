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
        let zones = (dto.blocks ?? []).enumerated().map { index, block in
            let slots = (block.segments ?? []).flatMap { segment in
                (segment.items ?? []).map { item in
                    let slotId = item.slot_id ?? item.item_id
                    let kind = mapSlotKind(item.kind)
                    let category = inferEquipmentCategory(slotId: slotId, title: item.title)
                    return ChecklistSlot(
                        id: slotId,
                        zoneId: block.block_id,
                        title: item.title,
                        prompt: item.prompt ?? item.title,
                        hint: item.hint,
                        kind: kind,
                        required: item.required ?? true,
                        targetCategory: kind == .photo ? category : nil,
                        factKeys: [],
                        choices: item.choices ?? [],
                        unit: item.unit,
                        status: mapSlotStatus(item.status),
                        capturedPhotoIds: [],
                        textAnswer: nil,
                        selectedChoice: nil,
                        numericAnswer: nil,
                        skipReason: nil
                    )
                }
            }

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
            templateName: dto.summary?.template_name ?? "Technical Visit Checklist",
            fetchedAt: fetchedAt,
            zones: zones
        )
    }

    static func inferEquipmentCategory(slotId: String, title: String) -> EquipmentCategory {
        let signal = "\(slotId) \(title)".lowercased()
        if signal.contains("main_fuse") || signal.contains("fuse_label") || signal.contains("nh00") {
            return .mainFuseLabel
        }
        if signal.contains("hak") || signal.contains("house_connection") || signal.contains("hausanschluss") {
            return .houseConnectionBox
        }
        if signal.contains("meter") || signal.contains("zähler") || signal.contains("zaehler") {
            return .meterCabinet
        }
        if signal.contains("roof_edge") || signal.contains("roof_closeup") || signal.contains("asbestos") {
            return .roofCloseUp
        }
        if signal.contains("roof") || signal.contains("dach") {
            return .roofOverview
        }
        if signal.contains("nameplate") || signal.contains("typenschild") {
            return .heaterNameplate
        }
        if signal.contains("outdoor") || signal.contains("hp_outdoor") || signal.contains("außen") {
            return .outdoorUnitLocation
        }
        if signal.contains("heat_pump") || signal.contains("wärmepumpe") {
            return .heatPump
        }
        if signal.contains("heating") || signal.contains("boiler") || signal.contains("heizung") {
            return .heatingSystem
        }
        return .other
    }

    private static func mapSlotKind(_ raw: String?) -> SlotKind {
        switch raw?.lowercased() {
        case "photo", "image": return .photo
        case "choice", "single_choice", "select", "bool", "boolean": return .choice
        case "number", "numeric", "integer", "float": return .number
        case "audio", "voice": return .audio
        case "freetext", "text", "note": return .freetext
        default: return .photo
        }
    }

    private static func mapSlotStatus(_ raw: String?) -> SlotStatus {
        switch raw?.lowercased() {
        case "captured", "answered", "done": return .captured
        case "verified": return .verified
        case "skipped": return .skipped
        case "retake", "retake_needed": return .retakeNeeded
        default: return .pending
        }
    }
}
