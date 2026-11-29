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
    let scheduledDate: String?
    let scheduledWindow: String?
    let isCurrentVisit: Bool
    let jobTypes: [JobType]
    let jobDescription: String
    var status: VisitStatus
    let checklistId: String
    var openFlagsCount: Int
    var pendingUploadCount: Int
    var filledItems: Int
    var totalItems: Int
    var photoCount: Int
    var audioCount: Int
    var vnbName: String?

    init(
        id: String,
        title: String,
        streetAddress: String,
        postalCode: String,
        city: String,
        homeownerName: String?,
        scheduledDate: String? = nil,
        scheduledWindow: String?,
        isCurrentVisit: Bool,
        jobTypes: [JobType],
        jobDescription: String,
        status: VisitStatus,
        checklistId: String,
        openFlagsCount: Int,
        pendingUploadCount: Int,
        filledItems: Int = 0,
        totalItems: Int = 0,
        photoCount: Int = 0,
        audioCount: Int = 0,
        vnbName: String? = nil
    ) {
        self.id = id
        self.title = title
        self.streetAddress = streetAddress
        self.postalCode = postalCode
        self.city = city
        self.homeownerName = homeownerName
        self.scheduledDate = scheduledDate
        self.scheduledWindow = scheduledWindow
        self.isCurrentVisit = isCurrentVisit
        self.jobTypes = jobTypes
        self.jobDescription = jobDescription
        self.status = status
        self.checklistId = checklistId
        self.openFlagsCount = openFlagsCount
        self.pendingUploadCount = pendingUploadCount
        self.filledItems = filledItems
        self.totalItems = totalItems
        self.photoCount = photoCount
        self.audioCount = audioCount
        self.vnbName = vnbName
    }

    var fullAddressLine: String {
        [postalCode, city].filter { !$0.isEmpty }.joined(separator: " ")
    }

    var compactScopeLine: String {
        jobTypes.map(\.displayName).joined(separator: " · ")
    }

    var scheduledDayDate: Date {
        if let raw = scheduledDate {
            let parts = raw.split(separator: "-")
            if parts.count == 3,
               let y = Int(parts[0]),
               let m = Int(parts[1]),
               let d = Int(parts[2]),
               let date = Calendar.current.date(from: DateComponents(year: y, month: m, day: d)) {
                return Calendar.current.startOfDay(for: date)
            }
        }
        return Calendar.current.startOfDay(for: Date())
    }
}

struct VisitFlagItem: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let title: String
    let detail: String
    let severity: FlagSeverity
    let reason: String?
    let itemId: String?
    let partId: String?
    var status: String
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
    let openFlags: [VisitFlagItem]
    let isFirstTechnicalVisit: Bool

    init(
        visitId: String,
        objectSummary: String?,
        jobDescription: String,
        jobTypes: [JobType],
        buildingType: BuildingType?,
        constructionYear: Int?,
        eraLabel: String?,
        collectedNotes: [String],
        priorRiskHints: [PriorRiskHint],
        pinnedPhotos: [PinnedEvidencePhoto],
        openFlags: [VisitFlagItem] = [],
        isFirstTechnicalVisit: Bool
    ) {
        self.visitId = visitId
        self.objectSummary = objectSummary
        self.jobDescription = jobDescription
        self.jobTypes = jobTypes
        self.buildingType = buildingType
        self.constructionYear = constructionYear
        self.eraLabel = eraLabel
        self.collectedNotes = collectedNotes
        self.priorRiskHints = priorRiskHints
        self.pinnedPhotos = pinnedPhotos
        self.openFlags = openFlags
        self.isFirstTechnicalVisit = isFirstTechnicalVisit
    }

    var hasCollectedData: Bool {
        let hasSummary = !(objectSummary?.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ?? true)
        return hasSummary
            || buildingType != nil
            || constructionYear != nil
            || !collectedNotes.isEmpty
            || !priorRiskHints.isEmpty
            || !pinnedPhotos.isEmpty
            || !openFlags.isEmpty
    }
}
