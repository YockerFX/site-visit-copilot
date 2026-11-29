# Spec 02: Home Page Visit List and Object Detail

**Wave:** 2A (Runs in parallel with Specs 04 and 06)
**Branch:** `feat/ios-home-detail`
**Owned Paths:** `ios/SiteVisit/Features/Home/`, `ios/SiteVisit/Features/ObjectDetail/`
**Dependencies:** Spec 01 (`Models/`, `DesignSystem/`, `Services/Protocols/`)

## 1. Goal

Build the Home page showing the list of homes that require a visit, and the Object Detail screen showing the object brief, job description, existing data, persistent job-type checklist status, and the single bottom button to start the house audit.

## 2. Home Page (`Features/Home/`)

### 2.1 User Experience Requirements

1. Display a simple, clean list of homes (visits) assigned to the consultant.
2. Place a greeting header (`Good morning, Uwe`) and a live `SyncStatusPill` in the top area.
3. Render each home as a high-contrast `ReonicAccentCard`:
   - Left `4 pt` vertical accent bar (`#4338CA` for current visit, `#2563EB` for upcoming, `#D97706` for action needed, `#16A34A` for submitted).
   - Address title (`18 pt` bold `#111827`, for example `Lindenweg 7`).
   - Postal code, city, and homeowner name (if present).
   - Scheduled time window and `"NOW"` indigo pill when `visit.isCurrentVisit == true`.
   - `JobTypeTagRow` showing job types (`Solar PV`, `Heat Pump`, `Battery`, `Wallbox`).
   - Short 1-line `jobDescription` preview.
   - `StatusBadge` showing `VisitStatus` with icon + label, plus open flag count when `openFlagsCount > 0`.
4. Open `AppRoute.objectDetail(visit)` with one tap on any card.
5. Support pull-to-refresh (`.refreshable`) and a clear retry button when loading fails.
6. Show a clean empty state when no visits are scheduled.

### 2.2 ViewModel (`VisitListViewModel.swift`)

```swift
@MainActor
@Observable
final class VisitListViewModel {
    private(set) var visits: [VisitSummary] = []
    private(set) var isLoading = false
    private(set) var errorMessage: String?

    private let repository: VisitRepository

    init(repository: VisitRepository) {
        self.repository = repository
    }

    func loadVisits() async
    func refresh() async
}
```

Rules:
1. Sort visits so `isCurrentVisit == true` appears first, followed by `needsFollowUp`, `inProgress`, `notStarted`, and finally `submitted` / `forcePassed`.
2. Keep `HomeView` free of sorting, formatting logic, and networking calls.

## 3. Object Detail Screen (`Features/ObjectDetail/`)

### 3.1 User Experience Requirements

Display all known information about the selected home in one vertical `ScrollView` with a sticky bottom action bar:

1. **Header & Job Type Section (Always Shown):**
   - Full street address, postal code, and city.
   - Prominent `JobTypeTagRow` displaying every `JobType` for the visit.
   - **Job Description** card showing what the consultant must fix or evaluate.
2. **Object Description Section:**
   - Show building type, construction year or era, and `objectSummary` when present.
   - If these fields are missing before the first visit, show a calm info row: `"Building details not recorded yet. Collect them during the house audit."`
3. **Already-Collected Data Section:**
   - When `brief.hasCollectedData == true`:
     - Show **Prior Watch-Outs / Flags** (`priorRiskHints`) with severity icon, title, norm reference (for example `VDE-AR-N 4100`), and short detail.
     - Show **Collected Notes** (`collectedNotes`) as clean bulleted rows.
     - Show **Pinned Photos** (`pinnedPhotos`) in a horizontal thumbnail strip when available.
   - When `brief.hasCollectedData == false` (first technical visit with minimal pre-visit data):
     - Show one clean card: `"First Technical Visit"` with subtitle `"No prior site data collected yet. Only the job type is known."`
     - Never show broken empty sections or red error banners for missing pre-visit data.
4. **Job-Type Checklist Readiness Card:**
   - Automatically fetch and bind the job-type checklist when entering `ObjectDetailView`.
   - While loading, show a compact progress indicator (`"Loading checklist for <Job Types>..."`).
   - When ready, display:
     - Checklist template name (for example `PV + Heat Pump Technical Visit`).
     - Slot count summary (for example `15 photo slots • 6 zones`).
     - Badge `"Saved on device for full visit"` so the consultant knows it works offline.
   - If checklist fetch fails, show an inline retry button (`"Retry Loading Checklist"`).
5. **Sticky Bottom Primary CTA (Single Button):**
   - Place one full-width `ReonicPrimaryButton` (`height >= 64 pt`) pinned to the bottom safe area over a solid `#FFFFFF` bar with top hairline border.
   - Label: `"Start House Audit"` (or `"Resume House Audit"` if persisted captures already exist for this visit).
   - Disable the button only while the initial checklist fetch is in progress or failed.
   - Tapping the button navigates to `AppRoute.activeAudit(visitId: visit.id, initialMode: .auto)`.

### 3.2 Persistent Checklist Lifecycle Rule

The fetched job-type checklist must remain bound to the visit for the full duration of the first technical visit:

1. On `ObjectDetailViewModel.load()`, first check `checklistService.loadPersistedChecklist(visitId:)`.
2. If a persisted checklist already exists for this visit, reuse it immediately so existing progress is never overwritten.
3. If no persisted checklist exists, call `checklistService.fetchAndLockChecklist(for: visit)` using the visit's `jobTypes` and `checklistId`.
4. Save the fetched checklist to local storage immediately before enabling `"Start House Audit"`.

### 3.3 ViewModel (`ObjectDetailViewModel.swift`)

```swift
@MainActor
@Observable
final class ObjectDetailViewModel {
    let visit: VisitSummary
    private(set) var brief: ObjectBrief?
    private(set) var checklist: AuditChecklist?
    private(set) var isLoadingBrief = false
    private(set) var isLoadingChecklist = false
    private(set) var errorMessage: String?

    var canStartAudit: Bool { checklist != nil && !isLoadingChecklist }
    var hasExistingProgress: Bool {
        guard let checklist else { return false }
        return checklist.allSlots.contains { $0.status != .pending }
    }
    var primaryButtonTitle: String {
        hasExistingProgress ? "Resume House Audit" : "Start House Audit"
    }

    init(
        visit: VisitSummary,
        repository: VisitRepository,
        checklistService: ChecklistService
    )

    func load() async
    func retryChecklistLoad() async
}
```

## 4. Accessibility and Field Usability

1. Every visit row card must have a minimum tap height of `88 pt`.
2. The bottom `"Start House Audit"` button must have a height of at least `64 pt` and high contrast (`#FFFFFF` on `#2563EB`).
3. Support Dynamic Type up to XXL without truncating the address, job type, or primary CTA label.
4. Require zero hidden swipe actions.

## 5. Unit Tests (`ios/SiteVisitTests/Home/` & `ObjectDetail/`)

1. `VisitListViewModelTests.swift`:
   - Loads and sorts visits with `isCurrentVisit` first and `submitted` last.
   - Sets `errorMessage` on repository error and clears it on successful retry.
2. `ObjectDetailViewModelTests.swift`:
   - Renders first-visit object cleanly when `brief.hasCollectedData == false` and only `jobTypes` are present.
   - Fetches and persists a job-type checklist on first open and enables `canStartAudit`.
   - Reuses an existing persisted checklist on second open without calling remote fetch again.
   - Switches `primaryButtonTitle` from `"Start House Audit"` to `"Resume House Audit"` when at least one slot is captured.
   - Keeps `canStartAudit == false` when checklist fetch fails and recovers on `retryChecklistLoad()`.

## 6. Verification

1. Run `./ios/cli sync && ./ios/cli check && ./ios/cli test`.
2. Capture headless Simulator screenshots for both screens:
   - `.build/screenshots/spec02-home.png`
   - `.build/screenshots/spec02-object-detail.png`
3. Inspect both screenshots to verify card spacing, job-type chips, and bottom button visibility.
