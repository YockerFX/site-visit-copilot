import Foundation

enum VerificationAdapter {
    static func mapReadinessReport(
        _ dto: ReadinessReportDTO,
        checkedAt: Date = Date()
    ) -> VerificationResult {
        var issues: [VerificationIssue] = []
        var seen = Set<String>()

        for item in dto.blocking_issues + dto.warnings {
            guard seen.insert(item.issue_id).inserted else { continue }
            let kind: VerificationIssueKind
            switch item.category.lowercased() {
            case "photo_quality": kind = .retakePhoto
            case "missing_photo", "missing_field": kind = .missingItem
            case "conflict": kind = .conflict
            default: kind = .riskFlag
            }
            issues.append(
                VerificationIssue(
                    id: item.issue_id,
                    kind: kind,
                    severity: mapSeverity(item.severity),
                    title: item.title,
                    instruction: item.detail,
                    reasonDetail: item.category.replacingOccurrences(of: "_", with: " ").capitalized,
                    slotId: item.part_id ?? item.item_id,
                    zoneId: nil,
                    itemId: item.item_id,
                    photoId: nil,
                    blocking: item.blocking,
                    isResolved: false
                )
            )
        }

        let outcome: VerificationOutcome = (dto.is_ready_to_leave && issues.isEmpty) ? .passed : .actionRequired
        return VerificationResult(
            visitId: dto.visit_id,
            checkedAt: checkedAt,
            outcome: outcome,
            summaryMessage: dto.summary_message,
            issues: issues
        )
    }

    static func mapVerificationResult(
        visitId: String,
        followUps: [FollowUpDTO],
        flags: [FlagDTO],
        checkedAt: Date = Date()
    ) -> VerificationResult {
        var issues: [VerificationIssue] = []
        var seenIds = Set<String>()

        for followUp in followUps {
            let issueId = "followup-\(followUp.id)"
            guard seenIds.insert(issueId).inserted else { continue }

            let kind: VerificationIssueKind
            let severity: FlagSeverity
            let title: String

            switch (followUp.kind ?? "").lowercased() {
            case "retake":
                kind = .retakePhoto
                severity = .warning
                title = "Photo Retake Needed"
            case "photo":
                kind = .missingItem
                severity = .warning
                title = "Missing Required Photo"
            case "confirm":
                kind = .conflict
                severity = .warning
                title = "Confirmation Needed"
            default:
                kind = .missingItem
                severity = .info
                title = "Missing Detail"
            }

            issues.append(
                VerificationIssue(
                    id: issueId,
                    kind: kind,
                    severity: severity,
                    title: title,
                    instruction: followUp.prompt ?? followUp.prompt_de ?? "Check this item on site.",
                    reasonDetail: followUp.why_de ?? followUp.reason,
                    slotId: followUp.slot_id,
                    zoneId: followUp.zone_id,
                    itemId: followUp.item_id,
                    photoId: nil,
                    blocking: (followUp.priority ?? 2) <= 2,
                    isResolved: false
                )
            )
        }

        for flag in flags {
            let statusLower = flag.status?.lowercased() ?? "open"
            guard statusLower != "resolved" && statusLower != "dismissed" else { continue }
            let issueId = "flag-\(flag.flag_id)"
            guard seenIds.insert(issueId).inserted else { continue }

            let severity = mapSeverity(flag.severity)
            let isConflict = (flag.reason?.lowercased().contains("conflict") == true)
                || (flag.title.lowercased().contains("conflict"))

            issues.append(
                VerificationIssue(
                    id: issueId,
                    kind: isConflict ? .conflict : .riskFlag,
                    severity: severity,
                    title: flag.title,
                    instruction: flag.detail ?? "Verify this site risk and document with photo or note.",
                    reasonDetail: flag.reason,
                    slotId: flag.part_id,
                    zoneId: nil,
                    itemId: flag.item_id,
                    photoId: nil,
                    blocking: severity == .critical || isConflict,
                    isResolved: false
                )
            )
        }

        let hasOpenIssues = !issues.isEmpty
        let outcome: VerificationOutcome = hasOpenIssues ? .actionRequired : .passed
        let summaryMessage = hasOpenIssues
            ? "\(issues.count) items need attention before leaving."
            : "All checks passed — ready to send to office."

        return VerificationResult(
            visitId: visitId,
            checkedAt: checkedAt,
            outcome: outcome,
            summaryMessage: summaryMessage,
            issues: issues
        )
    }

    private static func mapSeverity(_ raw: String?) -> FlagSeverity {
        switch raw?.lowercased() {
        case "critical", "high", "error": return .critical
        case "warning", "medium": return .warning
        default: return .info
        }
    }
}
