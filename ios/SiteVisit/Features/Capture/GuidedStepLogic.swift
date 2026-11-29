import Foundation

enum StatusStripTone: Equatable, Sendable {
    case saved
    case sending
    case offline
    case failed
}

struct VisitStatusStrip: Equatable, Sendable {
    let text: String
    let systemImage: String
    let tone: StatusStripTone
}

enum SafeToLeaveState: Equatable, Sendable {
    case safeToLeave
    case stillSending(count: Int)
    case uploadFailed(count: Int, reason: String?)

    static func from(snapshot: SyncQueueSnapshot) -> SafeToLeaveState {
        if snapshot.failedCount > 0 {
            return .uploadFailed(count: snapshot.failedCount, reason: snapshot.lastFailureReason)
        }
        let inFlight = snapshot.pendingCount + snapshot.syncingCount
        if inFlight > 0 {
            return .stillSending(count: inFlight)
        }
        return .safeToLeave
    }

    var isSafeToLeave: Bool {
        if case .safeToLeave = self { return true }
        return false
    }

    var headline: String {
        switch self {
        case .safeToLeave:
            return "Everything sent to the office. Safe to leave."
        case .stillSending(let count):
            let noun = count == 1 ? "photo" : "photos"
            return "\(count) \(noun) still sending. Keep the app open."
        case .uploadFailed(let count, _):
            let noun = count == 1 ? "photo" : "photos"
            return "\(count) \(noun) could not send. Tap Retry before leaving."
        }
    }

    var systemImage: String {
        switch self {
        case .safeToLeave:
            return "checkmark.circle.fill"
        case .stillSending:
            return "arrow.triangle.2.circlepath.circle.fill"
        case .uploadFailed:
            return "exclamationmark.triangle.fill"
        }
    }
}

enum GuidedStepPlanner {
    static func orderedSlots(from checklist: AuditChecklist) -> [ChecklistSlot] {
        let sortedZones = checklist.zones.sorted { $0.order < $1.order }
        let all = sortedZones.flatMap(\.slots)
        let required = all.filter(\.required)
        let optional = all.filter { !$0.required }
        return required + optional
    }

    static func nextActionableSlot(
        in checklist: AuditChecklist,
        preferredSlotId: String? = nil
    ) -> ChecklistSlot? {
        let ordered = orderedSlots(from: checklist)
        if let preferredSlotId,
           let match = ordered.first(where: { $0.id == preferredSlotId }) {
            return match
        }
        if let retake = ordered.first(where: { $0.status == .retakeNeeded }) {
            return retake
        }
        return ordered.first(where: { $0.status == .pending })
    }

    static func progress(for checklist: AuditChecklist) -> (completed: Int, total: Int) {
        let ordered = orderedSlots(from: checklist)
        let required = ordered.filter(\.required)
        let pool = required.isEmpty ? ordered : required
        let completed = pool.filter {
            $0.status == .captured || $0.status == .verified || $0.status == .skipped
        }.count
        return (completed: completed, total: pool.count)
    }

    static func statusStrip(
        completed: Int,
        total: Int,
        snapshot: SyncQueueSnapshot
    ) -> VisitStatusStrip {
        let countPrefix = "\(completed) of \(total)"
        if snapshot.failedCount > 0 {
            return VisitStatusStrip(
                text: "\(countPrefix) · \(snapshot.failedCount) failed",
                systemImage: "exclamationmark.icloud.fill",
                tone: .failed
            )
        }
        let sending = snapshot.pendingCount + snapshot.syncingCount
        if sending > 0 {
            return VisitStatusStrip(
                text: "\(countPrefix) · \(sending) sending",
                systemImage: "arrow.triangle.2.circlepath",
                tone: .sending
            )
        }
        if !snapshot.isOnline {
            return VisitStatusStrip(
                text: "\(countPrefix) · Saved on phone",
                systemImage: "wifi.slash",
                tone: .offline
            )
        }
        return VisitStatusStrip(
            text: "\(countPrefix) · All saved",
            systemImage: "checkmark.circle.fill",
            tone: .saved
        )
    }

    static func referenceIllustration(for slot: ChecklistSlot) -> (systemImage: String, coachingHint: CoachingHint) {
        if let category = slot.targetCategory {
            switch category {
            case .meterCabinet:
                return ("bolt.square.fill", .wholeCabinet)
            case .mainFuseLabel:
                return ("bolt.badge.a.fill", .stepCloser)
            case .houseConnectionBox:
                return ("shippingbox.fill", .moreLight)
            case .heaterNameplate:
                return ("tag.square.fill", .stepCloser)
            case .heatingSystem, .heatPump:
                return ("flame.fill", .wholeCabinet)
            case .roofOverview:
                return ("house.fill", .wholeCabinet)
            case .roofCloseUp:
                return ("square.grid.3x3.topleft.filled", .stepCloser)
            case .outdoorUnitLocation:
                return ("wind", .wholeCabinet)
            case .other:
                return ("camera.viewfinder", .holdStill)
            }
        }
        switch slot.kind {
        case .photo:
            return ("camera.viewfinder", .holdStill)
        case .choice:
            return ("checklist", .wholeCabinet)
        case .number:
            return ("ruler.fill", .stepCloser)
        case .freetext, .audio:
            return ("mic.fill", .holdStill)
        }
    }

    static func doneSpokenPhrase(for slot: ChecklistSlot) -> String {
        "\(slot.title) done"
    }
}

enum LeaveSiteGateBuilder {
    static func isPlannerRequest(id: String) -> Bool {
        id.hasPrefix("request-") || id.hasPrefix("followup-request-")
    }

    static func plannerRequestDisplayText(prompt: String) -> String {
        let trimmed = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.lowercased().hasPrefix("planner needs:") {
            return trimmed
        }
        return "Planner needs: \(trimmed)"
    }

    static func orderedIssues(_ issues: [VerificationIssue]) -> [VerificationIssue] {
        let unresolved = issues.filter { !$0.isResolved }
        return unresolved.enumerated().sorted { lhs, rhs in
            let lhsReq = lhs.element.isPlannerRequest || isPlannerRequest(id: lhs.element.id)
            let rhsReq = rhs.element.isPlannerRequest || isPlannerRequest(id: rhs.element.id)
            if lhsReq != rhsReq {
                return lhsReq
            }
            if lhs.element.priority != rhs.element.priority {
                return lhs.element.priority < rhs.element.priority
            }
            return lhs.offset < rhs.offset
        }.map(\.element)
    }

    static func gateSummaryText(from issues: [VerificationIssue]) -> String {
        let ordered = orderedIssues(issues)
        guard !ordered.isEmpty else {
            return "Everything looks complete. Ready to send to the office."
        }

        let requests = ordered.filter { $0.isPlannerRequest || isPlannerRequest(id: $0.id) }
        let nonRequests = ordered.filter { !($0.isPlannerRequest || isPlannerRequest(id: $0.id)) }
        let missing = nonRequests.filter { $0.kind == .missingItem || $0.kind == .retakePhoto }
        let toCheck = nonRequests.filter { $0.kind == .conflict || $0.kind == .riskFlag }

        var parts: [String] = []

        if !requests.isEmpty {
            let prompts = requests.map { cleanPhrase($0.instruction.isEmpty ? $0.title : $0.instruction) }
            parts.append("Planner needs: \(prompts.joined(separator: ", ")).")
        }

        if !missing.isEmpty {
            let label = missing.count == 1
                ? "One thing missing"
                : "\(countWord(missing.count)) things missing"
            let names = missing.map { cleanPhrase($0.title) }.joined(separator: ", ")
            parts.append("\(label): \(names).")
        }

        if !toCheck.isEmpty {
            let label = toCheck.count == 1
                ? "One thing to check"
                : "\(countWord(toCheck.count)) things to check"
            let names = toCheck.map { cleanPhrase($0.instruction.isEmpty ? $0.title : $0.instruction) }
                .joined(separator: ", ")
            parts.append("\(label): \(names).")
        }

        return parts.joined(separator: " ")
    }

    private static func countWord(_ count: Int) -> String {
        switch count {
        case 1: return "One"
        case 2: return "Two"
        case 3: return "Three"
        case 4: return "Four"
        case 5: return "Five"
        default: return "\(count)"
        }
    }

    private static func cleanPhrase(_ text: String) -> String {
        text
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "."))
    }
}

enum TalkFeedbackFormatter {
    static let recoveryMessage = "I didn't catch that. Say it again, or take a photo of the label."

    static func readBackLine(for transcript: String?) -> String? {
        guard let raw = transcript?.trimmingCharacters(in: .whitespacesAndNewlines),
              !raw.isEmpty else {
            return nil
        }

        let firstSentence: String
        if let periodRange = raw.range(of: ".") {
            firstSentence = String(raw[..<periodRange.lowerBound]).trimmingCharacters(in: .whitespacesAndNewlines)
        } else {
            firstSentence = raw
        }

        let maxLen = 85
        let snippet: String
        if firstSentence.count <= maxLen {
            snippet = firstSentence
        } else {
            let prefix = firstSentence.prefix(maxLen)
            if let lastSpace = prefix.lastIndex(of: " ") {
                snippet = String(prefix[..<lastSpace]) + "..."
            } else {
                snippet = String(prefix) + "..."
            }
        }
        return "Got it: \(snippet)"
    }
}
