import Foundation

enum AppRoute: Hashable {
    case objectDetail(VisitSummary)
    case activeAudit(visitId: String, initialMode: CaptureMode, focusSlotId: String? = nil)
    case auditReview(visitId: String)
    case auditSubmitted(visitId: String, wasForcePassed: Bool, reasonLabel: String?, note: String?, openItemCount: Int = 0)
}
