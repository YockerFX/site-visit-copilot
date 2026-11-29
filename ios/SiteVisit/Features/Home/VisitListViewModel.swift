import Foundation
import Observation

@MainActor
@Observable
final class VisitListViewModel {
    private(set) var visits: [VisitSummary] = []
    private(set) var isLoading = false
    private(set) var errorMessage: String?

    private let repositoryProvider: () -> VisitRepository

    init(repository: VisitRepository) {
        self.repositoryProvider = { repository }
    }

    init(repositoryProvider: @escaping () -> VisitRepository) {
        self.repositoryProvider = repositoryProvider
    }

    func loadVisits() async {
        guard !isLoading else { return }
        isLoading = true
        errorMessage = nil
        defer { isLoading = false }

        do {
            let fetched = try await repositoryProvider().fetchVisits()
            visits = Self.sortVisits(fetched)
        } catch is CancellationError {
            // Ignore task cancellation when user switches tabs mid-load.
        } catch let urlError as URLError where urlError.code == .cancelled {
            // Ignore URLSession task cancellation on tab transition.
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func refresh() async {
        errorMessage = nil
        do {
            let fetched = try await repositoryProvider().fetchVisits()
            visits = Self.sortVisits(fetched)
        } catch is CancellationError {
            // Ignore task cancellation.
        } catch let urlError as URLError where urlError.code == .cancelled {
            // Ignore URLSession cancellation.
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    /// The backend changed (Mock <-> Live): drop the old source's visits so a failing new
    /// source shows its error instead of silently keeping the previous source's data.
    func reloadForNewSource() async {
        visits = []
        await loadVisits()
    }

    static func sortVisits(_ visits: [VisitSummary]) -> [VisitSummary] {
        visits.sorted { lhs, rhs in
            if lhs.isCurrentVisit != rhs.isCurrentVisit {
                return lhs.isCurrentVisit && !rhs.isCurrentVisit
            }
            let lhsRank = sortRank(lhs.status)
            let rhsRank = sortRank(rhs.status)
            if lhsRank != rhsRank {
                return lhsRank < rhsRank
            }
            return lhs.streetAddress.localizedStandardCompare(rhs.streetAddress) == .orderedAscending
        }
    }

    private static func sortRank(_ status: VisitStatus) -> Int {
        switch status {
        case .needsFollowUp: return 0
        case .inProgress: return 1
        case .notStarted: return 2
        case .submitted, .forcePassed: return 3
        }
    }
}
