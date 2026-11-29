import Foundation

enum VisitAdapter {
    static func mapVisitSummary(_ dto: VisitSummaryDTO) -> VisitSummary {
        let jobTypes = mapJobTypes(dto.project_scope)
        let status = mapVisitStatus(
            submissionStatus: dto.submission_status,
            postVisitAction: dto.post_visit_action,
            openFlags: dto.open_flags_count ?? 0,
            filledItems: dto.filled_items ?? 0,
            photoCount: dto.photo_count ?? 0
        )
        let street = dto.street_address ?? dto.title ?? "Site Visit \(dto.visit_id)"

        return VisitSummary(
            id: dto.visit_id,
            title: dto.title ?? street,
            streetAddress: street,
            postalCode: dto.postal_code ?? "",
            city: dto.city ?? "",
            homeownerName: dto.homeowner_name,
            scheduledDate: dto.scheduled_date,
            scheduledWindow: dto.scheduled_window,
            isCurrentVisit: dto.is_current_visit ?? false,
            jobTypes: jobTypes.isEmpty ? [.pv] : jobTypes,
            jobDescription: dto.job_description ?? defaultJobDescription(for: jobTypes),
            status: status,
            checklistId: dto.checklist_id ?? "default-\(dto.visit_id)",
            openFlagsCount: dto.open_flags_count ?? 0,
            pendingUploadCount: 0,
            filledItems: dto.filled_items ?? 0,
            totalItems: dto.total_items ?? 0,
            photoCount: dto.photo_count ?? 0,
            audioCount: dto.audio_count ?? 0,
            vnbName: dto.vnb_name
        )
    }

    static func mapObjectBrief(_ dto: ChecklistYDTO, baseURL: URL? = nil) -> ObjectBrief {
        let intake = dto.intake
        let jobTypes = mapJobTypes(intake?.project_scope)
        let buildingType = intake?.building_type.flatMap(mapBuildingType)
        let hints = (dto.d3_insights ?? []).compactMap(mapD3Insight)
        let openFlags = (dto.flags ?? []).compactMap(mapFlag)

        var pinnedPhotos: [PinnedEvidencePhoto] = []
        var seenPhotoIds = Set<String>()
        if let baseURL {
            for block in dto.blocks ?? [] {
                for seg in block.segments ?? [] {
                    for item in seg.items ?? [] {
                        for part in item.parts ?? [] {
                            for photoId in part.attachment_ids ?? [] {
                                guard seenPhotoIds.insert(photoId).inserted else { continue }
                                pinnedPhotos.append(
                                    PinnedEvidencePhoto(
                                        id: photoId,
                                        label: part.label,
                                        localAssetName: nil,
                                        remoteURL: APIEndpoints.photoBytes(
                                            baseURL: baseURL,
                                            visitId: dto.visit_id,
                                            photoId: photoId
                                        )
                                    )
                                )
                            }
                        }
                    }
                }
            }
        }

        return ObjectBrief(
            visitId: dto.visit_id,
            objectSummary: intake?.object_summary,
            jobDescription: intake?.job_description ?? defaultJobDescription(for: jobTypes),
            jobTypes: jobTypes.isEmpty ? [.pv] : jobTypes,
            buildingType: buildingType,
            constructionYear: intake?.construction_year,
            eraLabel: formatEraLabel(intake?.era_bucket),
            collectedNotes: intake?.notes ?? [],
            priorRiskHints: hints,
            pinnedPhotos: pinnedPhotos,
            openFlags: openFlags,
            isFirstTechnicalVisit: intake?.is_first_technical_visit ?? (
                intake?.object_summary == nil
                    && buildingType == nil
                    && intake?.construction_year == nil
                    && (intake?.notes?.isEmpty ?? true)
                    && hints.isEmpty
                    && openFlags.isEmpty
                    && pinnedPhotos.isEmpty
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

    private static func mapVisitStatus(
        submissionStatus: String?,
        postVisitAction: String?,
        openFlags: Int,
        filledItems: Int,
        photoCount: Int
    ) -> VisitStatus {
        switch submissionStatus?.lowercased() {
        case "submitted": return .submitted
        case "exception": return .forcePassed
        case "in_progress": return openFlags > 0 ? .needsFollowUp : .inProgress
        case "not_started": return .notStarted
        default: break
        }

        switch postVisitAction?.lowercased() {
        case "submitted", "complete", "completed":
            return .submitted
        case "exception", "force_passed":
            return .forcePassed
        case "revisit", "followup", "needs_follow_up", "action_required":
            return .needsFollowUp
        case "in_progress":
            return .inProgress
        case "auto_approve":
            return (filledItems > 0 || photoCount > 0) ? .inProgress : .notStarted
        default:
            if openFlags > 0 { return .needsFollowUp }
            return (filledItems > 0 || photoCount > 0) ? .inProgress : .notStarted
        }
    }

    private static func mapFlag(_ dto: FlagDTO) -> VisitFlagItem? {
        let status = dto.status?.lowercased() ?? "open"
        guard status == "open" else { return nil }
        let sev: FlagSeverity
        switch dto.severity?.lowercased() {
        case "critical", "high": sev = .critical
        case "warning", "medium": sev = .warning
        default: sev = .info
        }
        return VisitFlagItem(
            id: dto.flag_id,
            title: dto.title,
            detail: dto.detail ?? "Check on site and document evidence.",
            severity: sev,
            reason: dto.reason,
            itemId: dto.item_id,
            partId: dto.part_id,
            status: status
        )
    }

    private static func mapD3Insight(_ dto: D3InsightDTO) -> PriorRiskHint? {
        let status = dto.status?.lowercased() ?? "active"
        if status == "dismissed" || status == "suppressed_silent_default" { return nil }
        let severity: FlagSeverity
        switch dto.tier?.lowercased() {
        case "high", "critical", "tier_1", "risk_prior":
            severity = (dto.posterior ?? 0) >= 0.7 ? .critical : .warning
        case "medium", "warning", "tier_2", "acoustic_check", "supposition_check":
            severity = .warning
        default:
            severity = .info
        }

        let costLabel: String?
        if let minCost = dto.cost_delta_eur_min, let maxCost = dto.cost_delta_eur_max, maxCost > 0 {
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

    private static func formatEraLabel(_ raw: String?) -> String? {
        guard let raw, !raw.isEmpty else { return nil }
        switch raw {
        case "pre_1919": return "Before 1919"
        case "2010_plus": return "2010 or newer"
        default: return raw.replacingOccurrences(of: "_", with: "–")
        }
    }

    private static func defaultJobDescription(for jobTypes: [JobType]) -> String {
        let names = (jobTypes.isEmpty ? [JobType.pv] : jobTypes).map(\.displayName).joined(separator: " · ")
        return "Site assessment · \(names)"
    }
}
