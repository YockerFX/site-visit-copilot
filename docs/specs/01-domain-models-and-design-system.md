# Spec 01: Domain Models, Design System, and App Shell

**Wave:** 1 (Blocks Waves 2 and 3)
**Branch:** `feat/ios-foundation`
**Owned Paths:** `ios/SiteVisit/Models/`, `ios/SiteVisit/DesignSystem/`, `ios/SiteVisit/App/`, `ios/SiteVisit/Features/Settings/`, `ios/SiteVisit/Services/Protocols/`

## 1. Goal

Define the shared Swift domain models, service protocols, Reonic design system, navigation shell, and Test Panel settings.
All downstream feature modules import only these domain models and protocols.

## 2. Shared Domain Models (`ios/SiteVisit/Models/`)

All models must conform to `Codable`, `Equatable`, `Hashable` (where used in navigation or sets), and `Sendable`.

### 2.1 Visit and Object Models (`VisitModels.swift`)

```swift
import Foundation

enum JobType: String, Codable, CaseIterable, Identifiable, Sendable {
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
}

enum BuildingType: String, Codable, CaseIterable, Sendable {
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

enum VisitStatus: String, Codable, Sendable {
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
    let status: VisitStatus
    let checklistId: String
    let openFlagsCount: Int
    let pendingUploadCount: Int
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
        objectSummary != nil
            || buildingType != nil
            || constructionYear != nil
            || !collectedNotes.isEmpty
            || !priorRiskHints.isEmpty
            || !pinnedPhotos.isEmpty
    }
}
```

### 2.2 Checklist and Capture Models (`AuditModels.swift`)

```swift
import Foundation

enum CaptureMode: String, Codable, CaseIterable, Identifiable, Sendable {
    case auto
    case manual

    var id: String { rawValue }
    var title: String { self == .auto ? "Auto" : "Manual" }
}

enum SlotKind: String, Codable, Sendable {
    case photo
    case choice
    case number
    case freetext
    case audio
}

enum SlotStatus: String, Codable, Sendable {
    case pending
    case captured
    case skipped
    case retakeNeeded = "retake_needed"
    case verified
}

enum EquipmentCategory: String, Codable, CaseIterable, Sendable {
    case meterCabinet = "meter_cabinet"
    case mainFuseLabel = "main_fuse_label"
    case houseConnectionBox = "house_connection_box"
    case heaterNameplate = "heater_nameplate"
    case heatingSystem = "heating_system"
    case heatPump = "heat_pump"
    case roofOverview = "roof"
    case roofCloseUp = "roof_closeup"
    case outdoorUnitLocation = "outdoor_unit"
    case other
}

struct ChecklistSlot: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let zoneId: String
    let title: String
    let prompt: String
    let hint: String?
    let kind: SlotKind
    let required: Bool
    let targetCategory: EquipmentCategory?
    let factKeys: [String]
    let choices: [String]
    let unit: String?
    var status: SlotStatus
    var capturedPhotoIds: [String]
    var textAnswer: String?
    var selectedChoice: String?
    var numericAnswer: Double?
    var skipReason: String?
}

struct ChecklistZone: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let title: String
    let order: Int
    var slots: [ChecklistSlot]
}

struct AuditChecklist: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let visitId: String
    let jobTypes: [JobType]
    let templateName: String
    let fetchedAt: Date
    var zones: [ChecklistZone]

    var allSlots: [ChecklistSlot] { zones.flatMap(\.slots) }
    var requiredPhotoSlots: [ChecklistSlot] { allSlots.filter { $0.kind == .photo && $0.required } }
    var completedRequiredCount: Int {
        allSlots.filter { $0.required && ($0.status == .captured || $0.status == .verified) }.count
    }
    var totalRequiredCount: Int { allSlots.filter(\.required).count }
}

enum CaptureSource: String, Codable, Sendable {
    case autoAI = "auto_ai"
    case manualCamera = "manual_camera"
    case demoPicker = "demo_picker"
}

struct CapturedPhoto: Identifiable, Hashable, Codable, Sendable {
    let id: String // Client UUID
    let visitId: String
    var slotId: String?
    var detectedCategory: EquipmentCategory?
    let localFilePath: String
    let capturedAt: Date
    let source: CaptureSource
    let sharpnessScore: Double?
    var syncState: SyncItemState
}

struct AudioNote: Identifiable, Hashable, Codable, Sendable {
    let id: String // Client UUID
    let visitId: String
    var zoneId: String?
    var slotId: String?
    let localFilePath: String
    let durationSeconds: TimeInterval
    let capturedAt: Date
    var transcriptPreview: String?
    var syncState: SyncItemState
}

struct OnDeviceDraftFact: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let key: String
    let value: String
    let confidence: Double
    let sourcePhotoId: String?
    let readableText: [String]
    let capturedAt: Date
    let isValidated: Bool // Always false for on-device drafts
}
```

### 2.3 Verification, Flags, and Force Pass Models (`VerificationModels.swift`)

```swift
import Foundation

enum FlagSeverity: String, Codable, Sendable {
    case info
    case warning
    case critical
}

enum VerificationIssueKind: String, Codable, Sendable {
    case retakePhoto = "retake_photo"
    case missingItem = "missing_item"
    case riskFlag = "risk_flag"
    case conflict
}

struct VerificationIssue: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let kind: VerificationIssueKind
    let severity: FlagSeverity
    let title: String
    let instruction: String
    let reasonDetail: String?
    let slotId: String?
    let zoneId: String?
    let itemId: String?
    let photoId: String?
    let blocking: Bool
    var isResolved: Bool
}

enum VerificationOutcome: String, Codable, Sendable {
    case passed
    case actionRequired = "action_required"
    case backendUnavailable = "backend_unavailable"
}

struct VerificationResult: Hashable, Codable, Sendable {
    let visitId: String
    let checkedAt: Date
    let outcome: VerificationOutcome
    let summaryMessage: String
    var issues: [VerificationIssue]

    var retakeIssues: [VerificationIssue] { issues.filter { !$0.isResolved && $0.kind == .retakePhoto } }
    var missingIssues: [VerificationIssue] { issues.filter { !$0.isResolved && $0.kind == .missingItem } }
    var riskAndConflictIssues: [VerificationIssue] {
        issues.filter { !$0.isResolved && ($0.kind == .riskFlag || $0.kind == .conflict) }
    }
    var hasBlockingIssues: Bool { issues.contains { !$0.isResolved && $0.blocking } }
}

enum ForcePassReason: String, Codable, CaseIterable, Identifiable, Sendable {
    case aiFalsePositive = "ai_false_positive"
    case areaInaccessible = "area_inaccessible"
    case homeownerFollowUp = "homeowner_followup"
    case consultantVerified = "consultant_verified"
    case other

    var id: String { rawValue }

    var label: String {
        switch self {
        case .aiFalsePositive: return "AI check incorrect — verified on site"
        case .areaInaccessible: return "Area locked or inaccessible"
        case .homeownerFollowUp: return "Homeowner will send photo later"
        case .consultantVerified: return "All required evidence is complete"
        case .other: return "Other field exception"
        }
    }
}

struct ForcePassRecord: Hashable, Codable, Sendable {
    let visitId: String
    let reason: ForcePassReason
    let note: String
    let overriddenIssueIds: [String]
    let confirmedByConsultant: Bool
    let createdAt: Date
}
```

### 2.4 Sync and Configuration Models (`SyncModels.swift`)

```swift
import Foundation

enum SyncItemState: String, Codable, Sendable {
    case capturedOffline = "captured_offline"
    case syncing
    case synced
    case failed
}

struct SyncQueueSnapshot: Equatable, Sendable {
    let isOnline: Bool
    let pendingCount: Int
    let syncingCount: Int
    let failedCount: Int
    let lastSyncedAt: Date?
}

enum OnDeviceAIEnginePreference: String, Codable, CaseIterable, Identifiable, Sendable {
    case auto
    case appleVisionOCR = "apple_vision_ocr"
    case gemmaLiteRT = "gemma_litert"
    case mock

    var id: String { rawValue }

    var label: String {
        switch self {
        case .auto: return "Auto (Gemma -> Vision OCR)"
        case .appleVisionOCR: return "Apple Vision OCR"
        case .gemmaLiteRT: return "Gemma 4 E2B (LiteRT-LM)"
        case .mock: return "Mock Detector (Demo)"
        }
    }
}
```

## 3. Service Protocols (`ios/SiteVisit/Services/Protocols/`)

Define small, testable Swift protocols so every feature works with both mock and live implementations.

| Protocol | File | Core Methods |
|---|---|---|
| `VisitRepository` | `VisitRepository.swift` | `fetchVisits() async throws -> [VisitSummary]`, `fetchObjectBrief(visitId: String) async throws -> ObjectBrief`, `updateVisitStatus(visitId: String, status: VisitStatus) async` |
| `ChecklistService` | `ChecklistService.swift` | `fetchAndLockChecklist(for visit: VisitSummary) async throws -> AuditChecklist`, `loadPersistedChecklist(visitId: String) async -> AuditChecklist?`, `saveChecklist(_ checklist: AuditChecklist) async throws` |
| `AuditSyncService` | `AuditSyncService.swift` | `submitAudit(visitId: String, checklist: AuditChecklist, photos: [CapturedPhoto], audioNotes: [AudioNote], draftFacts: [OnDeviceDraftFact]) async throws -> VerificationResult`, `fetchVerification(visitId: String) async throws -> VerificationResult`, `completeVisit(visitId: String, forcePass: ForcePassRecord?) async throws` |
| `OfflineQueueService` | `OfflineQueueService.swift` | `enqueuePhoto(...) async throws`, `enqueueAudio(...) async throws`, `flushPendingJobs() async`, `snapshot: SyncQueueSnapshot` |
| `OnDeviceVisionService` | `OnDeviceVisionService.swift` | `engineName: String`, `isReady: Bool`, `prepare() async throws`, `analyze(jpegData: Data, activeChecklist: AuditChecklist) async throws -> VisionRecognitionResult` |
| `AudioRecorderService` | `AudioRecorderService.swift` | `isRecording: Bool`, `elapsedSeconds: TimeInterval`, `meterLevel: Float`, `startRecording(visitId: String) async throws -> URL`, `stopRecording() async throws -> AudioNote` |

## 4. Reonic Design System (`ios/SiteVisit/DesignSystem/`)

### 4.1 Design Tokens (`ReonicTheme.swift`)

| Token | Value | Usage |
|---|---|---|
| `ReonicTheme.Colors.canvas` | `#F8F9FA` | Page background |
| `ReonicTheme.Colors.card` | `#FFFFFF` | Card background |
| `ReonicTheme.Colors.border` | `#E5E7EB` | 1 pt card stroke |
| `ReonicTheme.Colors.primaryBlue` | `#2563EB` | Primary action button fill |
| `ReonicTheme.Colors.accentIndigo` | `#4338CA` | Left card stripe, waveform bars |
| `ReonicTheme.Colors.accentIndigoTint` | `#EEF2FF` | `"NOW"` pill background |
| `ReonicTheme.Colors.textPrimary` | `#111827` | High-contrast titles and body |
| `ReonicTheme.Colors.textSecondary` | `#6B7280` | Secondary labels |
| `ReonicTheme.Colors.success` / `successTint` | `#16A34A` / `#DCFCE7` | Verified and passed states |
| `ReonicTheme.Colors.warning` / `warningTint` | `#D97706` / `#FEF3C7` | Retake and medium flags |
| `ReonicTheme.Colors.danger` / `dangerTint` | `#DC2626` / `#FEE2E2` | Recording dot and critical flags |
| `ReonicTheme.DomainColors` | Solar `#FEF3C7`, Battery `#DCFCE7`, Electrical `#DBEAFE`, Heat Pump `#FEE2E2` | 4-domain pastel bar and job-type chips |
| `ReonicTheme.Metrics.minButtonHeight` | `60 pt` | Minimum height for primary interactive controls |
| `ReonicTheme.Metrics.cardCornerRadius` | `14 pt` | Standard card corner radius |

### 4.2 Reusable Components (`ReonicComponents.swift`)

1. `ReonicPrimaryButton`: Full-width `#2563EB` rounded pill, height `>= 60 pt`, `20 pt` bold white label, optional SF Symbol icon, loading spinner support.
2. `ReonicSecondaryButton`: Full-width bordered button, height `>= 60 pt`, `#111827` text on `#FFFFFF`.
3. `ReonicAccentCard`: White card with `14 pt` corner radius, `1 pt` `#E5E7EB` stroke, and optional `4 pt` left indigo/status stripe.
4. `JobTypeTagRow`: Wrapping horizontal chips showing each `JobType` in its Reonic pastel tint with icon + text.
5. `StatusBadge`: Capsule pairing an SF Symbol icon, text label, and accessible foreground/tint color.
6. `SyncStatusPill`: Compact top-bar indicator showing `Synced`, `X Pending Offline`, or `Syncing...`.
7. `WaveformCard`: Reonic `Meeting-Assistent` style audio recording card with live red dot, vertical indigo level bars, and monospace timer.

## 5. App Shell, Navigation, and Settings Test Panel (`App/` & `Features/Settings/`)

### 5.1 Typed Navigation (`AppRoute.swift`)

```swift
enum AppRoute: Hashable {
    case objectDetail(VisitSummary)
    case activeAudit(visitId: String, initialMode: CaptureMode)
    case auditReview(visitId: String)
    case auditSubmitted(visitId: String, wasForcePassed: Bool)
}
```

Rules:
1. Keep the 3-tab root shell (`Home`, `Schedule`, `Settings`) from `ADR-005`.
2. Hide the bottom tab bar via `.toolbar(.hidden, for: .tabBar)` whenever the user pushes `activeAudit`, `auditReview`, or `auditSubmitted`.
3. Inject all services through one `@Observable` `AppContainer` stored in `SiteVisitApp`.

### 5.2 Settings Test Panel (`TestPanelSettingsView.swift`)

Provide clean controls for field testing and stage demos:
1. **Backend Mode Toggle:** `Mock Offline Demo` vs. `Live Backend`.
2. **Backend Base URL Text Field:** Defaults to `http://localhost:8000` (editable, stored in `UserDefaults`).
3. **On-Device AI Engine Picker:** `Auto`, `Apple Vision OCR`, `Gemma 4 E2B (LiteRT-LM)`, `Mock`.
4. **Simulate Offline Mode Toggle:** Forces `OfflineQueueService` into offline queuing for testing basements.
5. **Reset Local Demo Data Button:** Clears persisted local checklists, photos, and queue jobs.

## 6. Unit Tests (`ios/SiteVisitTests/`)

Add tests covering:
1. `VisitModelsTests.swift`: `ObjectBrief.hasCollectedData` returns `false` when only `jobTypes` and `jobDescription` exist; returns `true` when any note, year, or risk hint exists.
2. `AuditModelsTests.swift`: `AuditChecklist.completedRequiredCount` and `totalRequiredCount` calculate accurately across zones.
3. `VerificationModelsTests.swift`: `VerificationResult` filters `retakeIssues`, `missingIssues`, `riskAndConflictIssues`, and `hasBlockingIssues` accurately when issues toggle `isResolved`.
4. `AppConfigTests.swift`: `AppConfig` persists backend URL, mock toggle, and AI engine preference in isolated `UserDefaults`.

## 7. Verification

1. Run `./ios/cli sync && ./ios/cli check && ./ios/cli test`.
2. Run `./ios/cli run --headless --screenshot .build/screenshots/spec01-settings.png` and verify layout readability.
