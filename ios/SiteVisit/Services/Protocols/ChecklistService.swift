import Foundation

protocol ChecklistService: Sendable {
    func fetchAndLockChecklist(for visit: VisitSummary) async throws -> AuditChecklist
    func loadPersistedChecklist(visitId: String) async -> AuditChecklist?
    func saveChecklist(_ checklist: AuditChecklist) async throws
}
