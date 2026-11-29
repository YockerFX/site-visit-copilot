import Foundation

protocol VisitRepository: Sendable {
    func fetchVisits() async throws -> [VisitSummary]
    func fetchObjectBrief(visitId: String) async throws -> ObjectBrief
    func updateVisitStatus(visitId: String, status: VisitStatus) async
}
