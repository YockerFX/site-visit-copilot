import Foundation

enum VisitAdapter {
    static func mapVisitSummary(_ dto: VisitSummaryDTO) -> VisitSummary {
        let jobTypes = mapJobTypes(dto.project_scope)
        let status = mapVisitStatus(postVisitAction: dto.post_visit_action, openFlags: dto.open_flags_count ?? 0)
        let street = dto.street_address ?? dto.title ?? "Site Visit \(dto.visit_id)"

        return VisitSummary(
            id: dto.visit_id,
            title: dto.title ?? street,
            streetAddress: street,
            postalCode: dto.postal_code ?? "",
            city: dto.city ?? "",
            homeownerName: dto.homeowner_name,
            scheduledWindow: dto.scheduled_window,
            isCurrentVisit: dto.is_current_visit ?? false,
            jobTypes: jobTypes.isEmpty ? [.pv] : jobTypes,
            jobDescription: dto.job_description ?? defaultJobDescription(for: jobTypes),
            status: status,
            checklistId: dto.checklist_id ?? "default-\(dto.visit_id)",
            openFlagsCount: dto.open_flags_count ?? 0,
            pendingUploadCount: 0
        )
    }

    static func mapObjectBrief(_ dto: ChecklistYDTO) -> ObjectBrief {
        let intake = dto.intake
        let jobTypes = mapJobTypes(intake?.project_scope)
        let buildingType = intake?.building_type.flatMap(mapBuildingType)
        let hints = (dto.d3_insights ?? []).compactMap(mapD3Insight)

        return ObjectBrief(
            visitId: dto.visit_id,
            objectSummary: intake?.object_summary,
            jobDescription: intake?.job_description ?? defaultJobDescription(for: jobTypes),
            jobTypes: jobTypes.isEmpty ? [.pv] : jobTypes,
            buildingType: buildingType,
            constructionYear: intake?.construction_year,
            eraLabel: intake?.era_bucket,
            collectedNotes: intake?.notes ?? [],
            priorRiskHints: hints,
            pinnedPhotos: [],
            isFirstTechnicalVisit: intake?.is_first_technical_visit ?? (
                intake?.object_summary == nil
                    && buildingType == nil
                    && intake?.construction_year == nil
                    && (intake?.notes?.isEmpty ?? true)
                    && hints.isEmpty
            )
        )
    }

    static func mapJobTypes(_ raw: [String]?) -> [JobType] {
        guard let raw else { return [] }
        return raw.compactMap { token in
            switch token.lowercased().trimmingCharacters(in: .whitespacesAndNewlines) {
            case "pv", "solar", "solar_pv": return .pv
            case "heat_pump", "heatpump", "wp", "waermepumpe": return .heatPump
            case "battery", "storage", "speicher": return .battery
            case "wallbox", "ev", "ev_charger": return .wallbox
            default: return nil
            }
        }
    }

    static func mapBuildingType(_ raw: String) -> BuildingType? {
        switch raw.lowercased() {
        case "sfh", "single_family", "efh": return .singleFamily
        case "mfh", "multi_family": return .multiFamily
        case "semi_detached", "dhh": return .semiDetached
        case "terraced", "rh": return .terraced
        case "commercial", "gewerbe": return .commercial
        default: return nil
        }
    }

    private static func mapVisitStatus(postVisitAction: String?, openFlags: Int) -> VisitStatus {
        switch postVisitAction?.lowercased() {
        case "submitted", "complete", "completed":
            return .submitted
        case "exception", "force_passed":
            return .forcePassed
        case "in_progress":
            return .inProgress
        case "followup", "needs_follow_up", "action_required":
            return .needsFollowUp
        default:
            return openFlags > 0 ? .needsFollowUp : .notStarted
        }
    }

    private static func mapD3Insight(_ dto: D3InsightDTO) -> PriorRiskHint? {
        if dto.status?.lowercased() == "dismissed" { return nil }
        let severity: FlagSeverity
        switch dto.tier?.lowercased() {
        case "high", "critical", "tier_1": severity = .critical
        case "medium", "warning", "tier_2": severity = .warning
        default: severity = .info
        }

        let costLabel: String?
        if let minCost = dto.cost_delta_eur_min, let maxCost = dto.cost_delta_eur_max {
            costLabel = "+€\(minCost)–€\(maxCost)"
        } else {
            costLabel = nil
        }

        return PriorRiskHint(
            id: dto.d3_fact_id,
            title: dto.title,
            detail: dto.action_prompt ?? "Verify on site during technical visit.",
            severity: severity,
            normReference: dto.norm_ref,
            costDeltaLabel: costLabel
        )
    }

    private static func defaultJobDescription(for jobTypes: [JobType]) -> String {
        let names = (jobTypes.isEmpty ? [JobType.pv] : jobTypes).map(\.displayName).joined(separator: " + ")
        return "Technical site assessment for \(names) installation."
    }
}
