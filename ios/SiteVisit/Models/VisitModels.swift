// App-side visit models for the backend's `/api/visits` pipeline contract (visit list,
// object brief, prior risk hints), mapped from `Services/DTO/VisitContractsDTO.swift`.
// Used by the visits list and the audit capture flow. The voice copilot tab uses the
// separate `/api/checklists` contract in `ChecklistModels.swift`.

import Foundation

enum JobType: String, Codable, CaseIterable, Identifiable, Hashable, Sendable {
    case pv
    case heatPump = "heat_pump"
    case battery
    case wallbox

    var id: String { rawValue }

    var displayName: String {
        switch self {
        case .pv: return "Solar PV"
        case .heatPump: return "Heat Pump"
        case .battery: return "Battery"
        case .wallbox: return "Wallbox"
        }
    }

    var systemImage: String {
        switch self {
        case .pv: return "sun.max.fill"
        case .heatPump: return "flame.fill"
        case .battery: return "battery.100.bolt"
        case .wallbox: return "bolt.car.fill"
        }
    }
}

enum BuildingType: String, Codable, CaseIterable, Hashable, Sendable {
    case singleFamily = "sfh"
    case multiFamily = "mfh"
    case semiDetached = "semi_detached"
    case terraced
    case commercial

    var displayName: String {
        switch self {
        case .singleFamily: return "Single-Family House"
        case .multiFamily: return "Multi-Family House"
        case .semiDetached: return "Semi-Detached House"
        case .terraced: return "Terraced House"
        case .commercial: return "Commercial Building"
        }
    }
}

enum VisitStatus: String, Codable, Hashable, Sendable {
    case notStarted = "not_started"
    case inProgress = "in_progress"
    case needsFollowUp = "needs_follow_up"
    case submitted
    case forcePassed = "force_passed"

    var label: String {
        switch self {
        case .notStarted: return "Not Started"
        case .inProgress: return "In Progress"
        case .needsFollowUp: return "Action Needed"
        case .submitted: return "Submitted"
        case .forcePassed: return "Force Passed"
        }
    }

    var systemImage: String {
        switch self {
        case .notStarted: return "clock"
        case .inProgress: return "camera.fill"
        case .needsFollowUp: return "exclamationmark.triangle.fill"
        case .submitted: return "checkmark.circle.fill"
        case .forcePassed: return "checkmark.shield.fill"
        }
    }
}

struct VisitSummary: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let title: String
    let streetAddress: String
    let postalCode: String
    let city: String
    let homeownerName: String?
    let scheduledWindow: String?
    let isCurrentVisit: Bool
    let jobTypes: [JobType]
    let jobDescription: String
    var status: VisitStatus
    let checklistId: String
    var openFlagsCount: Int
    var pendingUploadCount: Int

    var fullAddressLine: String {
        "\(postalCode) \(city)"
    }
}

struct PriorRiskHint: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let title: String
    let detail: String
    let severity: FlagSeverity
    let normReference: String?
    let costDeltaLabel: String?
}

struct PinnedEvidencePhoto: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let label: String
    let localAssetName: String?
    let remoteURL: URL?
}

struct ObjectBrief: Hashable, Codable, Sendable {
    let visitId: String
    let objectSummary: String?
    let jobDescription: String
    let jobTypes: [JobType]
    let buildingType: BuildingType?
    let constructionYear: Int?
    let eraLabel: String?
    let collectedNotes: [String]
    let priorRiskHints: [PriorRiskHint]
    let pinnedPhotos: [PinnedEvidencePhoto]
    let isFirstTechnicalVisit: Bool

    var hasCollectedData: Bool {
        let hasSummary = !(objectSummary?.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ?? true)
        return hasSummary
            || buildingType != nil
            || constructionYear != nil
            || !collectedNotes.isEmpty
            || !priorRiskHints.isEmpty
            || !pinnedPhotos.isEmpty
    }
}
