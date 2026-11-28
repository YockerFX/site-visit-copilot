import Foundation

struct LocalTriggerAlert: Identifiable, Equatable, Sendable {
    let id: String
    let title: String
    let message: String
    let targetSlotId: String
    let severity: FlagSeverity
}

enum TriggerOperator: String, Codable, Sendable {
    case lt
    case lte
    case gt
    case gte
    case eq
    case neq
    case `in`
    case missing
    case present
}

enum TriggerValue: Equatable, Sendable {
    case number(Double)
    case bool(Bool)
    case string(String)
    case stringList([String])
    case none
}

struct TriggerCondition: Equatable, Sendable {
    let factKey: String
    let op: TriggerOperator
    let value: TriggerValue
}

struct TriggerRule: Identifiable, Equatable, Sendable {
    let id: String
    let title: String
    let alertPrompt: String
    let targetSlotId: String
    let severity: FlagSeverity
    let conditions: [TriggerCondition]
}

final class TriggerRuleEvaluator {
    let rules: [TriggerRule]
    private var firedRuleIds: Set<String> = []

    static let defaultRules: [TriggerRule] = [
        TriggerRule(
            id: "asbestos_suspicion",
            title: "Possible Asbestos Roof",
            alertPrompt: "Possible asbestos roof. Take a close-up photo of the roof edge.",
            targetSlotId: "roof_edge_closeup",
            severity: .critical,
            conditions: [
                TriggerCondition(factKey: "building.year", op: .lt, value: .number(1993)),
                TriggerCondition(factKey: "roof.material", op: .in, value: .stringList(["fibre_cement", "corrugated_cement"])),
            ]
        ),
        TriggerRule(
            id: "main_fuse_unreadable",
            title: "Main Fuse Unreadable",
            alertPrompt: "Main fuse rating is unreadable. Take a sharper close-up.",
            targetSlotId: "main_fuse_label",
            severity: .warning,
            conditions: [
                TriggerCondition(factKey: "house_connection.main_fuse_label_captured", op: .eq, value: .bool(true)),
                TriggerCondition(factKey: "house_connection.main_fuse_a", op: .missing, value: .none),
            ]
        ),
        TriggerRule(
            id: "old_meter_cabinet",
            title: "Old Meter Cabinet Detected",
            alertPrompt: "Old meter cabinet detected. Capture interior and top space.",
            targetSlotId: "meter_cabinet_interior",
            severity: .warning,
            conditions: [
                TriggerCondition(factKey: "meter_cabinet.age_class", op: .eq, value: .string("pre_1990")),
            ]
        ),
    ]

    init(rules: [TriggerRule] = TriggerRuleEvaluator.defaultRules) {
        self.rules = rules
    }

    func reset() {
        firedRuleIds.removeAll()
    }

    func evaluate(facts: [String: String]) -> [LocalTriggerAlert] {
        var alerts: [LocalTriggerAlert] = []
        for rule in rules where !firedRuleIds.contains(rule.id) {
            let allMatched = rule.conditions.allSatisfy { matches($0, in: facts) }
            if allMatched {
                firedRuleIds.insert(rule.id)
                alerts.append(
                    LocalTriggerAlert(
                        id: rule.id,
                        title: rule.title,
                        message: rule.alertPrompt,
                        targetSlotId: rule.targetSlotId,
                        severity: rule.severity
                    )
                )
            }
        }
        return alerts
    }

    private func matches(_ condition: TriggerCondition, in facts: [String: String]) -> Bool {
        let raw = facts[condition.factKey]?.trimmingCharacters(in: .whitespacesAndNewlines)
        let isMissing = raw == nil || raw?.isEmpty == true || raw?.lowercased() == "unknown"

        switch condition.op {
        case .missing:
            return isMissing
        case .present:
            return !isMissing
        case .eq:
            guard let raw, !isMissing else { return false }
            return compareEqual(raw: raw, expected: condition.value)
        case .neq:
            guard let raw, !isMissing else { return false }
            return !compareEqual(raw: raw, expected: condition.value)
        case .in:
            guard let raw, !isMissing, case .stringList(let list) = condition.value else { return false }
            return list.contains { $0.caseInsensitiveCompare(raw) == .orderedSame }
        case .lt, .lte, .gt, .gte:
            guard let raw, let actual = Double(raw), case .number(let expected) = condition.value else { return false }
            switch condition.op {
            case .lt: return actual < expected
            case .lte: return actual <= expected
            case .gt: return actual > expected
            case .gte: return actual >= expected
            default: return false
            }
        }
    }

    private func compareEqual(raw: String, expected: TriggerValue) -> Bool {
        switch expected {
        case .string(let s):
            return raw.caseInsensitiveCompare(s) == .orderedSame
        case .bool(let b):
            return (raw.lowercased() == "true") == b
        case .number(let n):
            return Double(raw) == n
        case .stringList(let list):
            return list.contains { $0.caseInsensitiveCompare(raw) == .orderedSame }
        case .none:
            return raw.isEmpty
        }
    }
}
