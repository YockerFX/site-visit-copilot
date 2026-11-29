import Foundation

enum VerificationAdapter {
    static func mapVerificationResult(
        visitId: String,
        followUps: [FollowUpDTO],
        flags: [FlagDTO],
        checkedAt: Date = Date()
    ) -> VerificationResult {
        var issues: [VerificationIssue] = []
        var seenIds = Set<String>()

        for followUp in followUps {
            let isRequest = followUp.id.hasPrefix("request-")
            let issueId = isRequest ? followUp.id : "followup-\(followUp.id)"
            guard seenIds.insert(issueId).inserted else { continue }

            let kind: VerificationIssueKind
            let severity: FlagSeverity
            let title: String

            if isRequest {
                kind = .missingItem
                severity = .critical
                title = "Planner Request"
            } else {
                switch followUp.kind.lowercased() {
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
            }

            let priority = followUp.priority ?? (isRequest ? 1 : (kind == .conflict ? 3 : 2))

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
                    blocking: priority <= 2,
                    isResolved: false,
                    priority: priority,
                    choices: followUp.choices ?? [],
                    isPlannerRequest: isRequest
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
                    slotId: nil,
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
