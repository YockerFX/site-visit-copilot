import Foundation

/// Offline check run when Uwe leaves a zone, so he learns about gaps while he is still standing there.
enum ZoneCheck {
    /// Titles of required slots in `zone` whose ids are not in `captured`, in checklist order.
    static func zoneCheck(zone: ChecklistZone, captured: Set<String>) -> [String] {
        zone.slots
            .filter { $0.required && !captured.contains($0.id) }
            .map(\.title)
    }

    /// Skipped slots count as handled: a skip carries an explicit reason, so nagging again would be noise.
    static func completedSlotIds(in checklist: AuditChecklist) -> Set<String> {
        Set(
            checklist.allSlots
                .filter { $0.status == .captured || $0.status == .verified || $0.status == .skipped }
                .map(\.id)
        )
    }
}
