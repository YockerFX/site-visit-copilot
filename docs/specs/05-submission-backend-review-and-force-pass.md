# Spec 05: Backend Submission, Risk Verification Loop, and Force Pass

**Wave:** 3B (Requires Specs 01 and 06; runs in parallel with Spec 03)
**Branch:** `feat/ios-review-force-pass`
**Owned Paths:** `ios/SiteVisit/Features/Review/`
**Dependencies:** Spec 01 (`Models/`, `DesignSystem/`, `Services/Protocols/`), Spec 06 (`AuditSyncService`, `OfflineQueueService`)

## 1. Goal

Build the post-capture submission and verification workflow reached when the consultant taps **`Submit Audit`** from either Auto Mode or Manual Mode.
Send all captured media, answers, audio notes, and draft facts to the backend, show actionable retake/missing/risk feedback, allow targeted fixes, and provide a clear **Force Pass** override when the consultant confirms everything is in place.

## 2. User Flow State Machine

```mermaid
stateDiagram-v2
    [*] --> Submitting
    Submitting --> Passed : Backend returns 0 blocking issues
    Submitting --> ActionRequired : Backend returns retakes, missing items, or risk flags
    Submitting --> BackendUnavailable : Offline or server timeout (data saved in OfflineQueue)

    ActionRequired --> ResolvingItem : Consultant taps Retake / Add Photo / Add Note
    ResolvingItem --> Submitting : Consultant re-submits fixes
    ActionRequired --> ForcePassSheet : Consultant taps Force Pass

    BackendUnavailable --> Submitting : Consultant taps Retry Check
    BackendUnavailable --> ForcePassSheet : Consultant taps Force Pass (Offline Queue)

    ForcePassSheet --> Submitted : Consultant confirms reason and overrides
    Passed --> Submitted : Consultant taps Finish & Send Audit
    Submitted --> [*] : Return to Home Visit List
```

## 3. Submission Progress View (`AuditReviewView.swift` — Submitting State)

While `submitAudit(...)` runs, show a calm, high-contrast progress card with three explicit step rows:
1. `Uploading photos and audio notes`
2. `Checking photo clarity and framing`
3. `Checking required slots and site risks`

Provide a `Cancel / Back to Capture` button only before upload completes; never lose local data on cancellation.

## 4. Verification Results UI (`AuditReviewView.swift`)

### 4.1 Outcome Header Banner
- **Passed (`outcome == .passed`):** Green card with checkmark icon (`"All checks passed — ready to send to office"`).
- **Action Required (`outcome == .actionRequired`):** Amber/red card (`"<N> items need attention before leaving"`).
- **Backend Unavailable (`outcome == .backendUnavailable`):** Neutral indigo/amber card (`"Offline or server unreachable. All photos and notes are safely saved on this iPhone."`).

### 4.2 Grouped Action Buckets

Display open issues in three clear sections (hide any empty section):

1. **Photos to Retake (`retakeIssues`):**
   - Example: `"Basement access photo is blurry and dark"` / `"Main fuse rating not readable"`.
   - Card includes warning icon, plain-English instruction, and **`Retake Photo`** button (`>= 60 pt`).
   - Tapping launches targeted camera capture for `issue.slotId` (or returns to active audit focused on that slot).
2. **Missing Photos and Details (`missingIssues`):**
   - Example: `"House connection box (HAK) photo is missing"`.
   - Card includes amber badge, instruction, and **`Capture Now`** button (`>= 60 pt`).
3. **Risk Flags and Conflicts (`riskAndConflictIssues`):**
   - Example: `"Possible asbestos garage roof — roof edge close-up recommended"` or `"Hot water conflict: photo shows 150 L tank, note says instantaneous heater"`.
   - Card displays severity badge (`Critical`, `Warning`, `Info`), evidence detail, and actions:
     - **`Add Detail Photo`** or **`Record Clarifying Note`** (when visual/audio evidence is needed).
     - **`Confirm on Site`** / **`Mark Resolved`** (adds consultant resolution note so backend does not overwrite it).

### 4.3 Bottom Action Area

1. When `result.outcome == .passed` (or `hasBlockingIssues == false`):
   - Primary green button (`>= 64 pt`): **`Finish & Send Audit`**.
2. When `result.hasBlockingIssues == true` or `result.outcome == .actionRequired`:
   - Primary blue button (`>= 64 pt`): **`Re-Check Visit`** (enabled after consultant fixes at least one item or adds new evidence; also always tappable to refresh backend check).
   - Clear secondary button (`>= 60 pt`): **`Everything Is in Place — Force Pass`**.
3. When `result.outcome == .backendUnavailable`:
   - Primary blue button (`>= 64 pt`): **`Retry Backend Check`**.
   - Clear secondary button (`>= 60 pt`): **`Force Pass & Queue Offline`**.

## 5. Force Pass Override Sheet (`ForcePassSheetView.swift`)

The consultant must always be able to pass the verification gate if AI checks malfunction, misclassify a valid photo, or flag an area that is genuinely locked/inaccessible (`ADR-011`).

### 5.1 Required Elements

1. **Title:** `"Force Pass Audit"`
2. **Summary Box:** Lists the count of unresolved items being overridden (for example `"Overriding 2 open checks: Blurry basement photo, Missing HAK photo"`).
3. **Reason Picker (Single-Select Large Chips, `>= 54 pt` height):**
   - `AI check incorrect — verified on site` (`ForcePassReason.aiFalsePositive`)
   - `Area locked or inaccessible` (`ForcePassReason.areaInaccessible`)
   - `Homeowner will send photo later` (`ForcePassReason.homeownerFollowUp`)
   - `All required evidence is complete` (`ForcePassReason.consultantVerified`)
   - `Other field exception` (`ForcePassReason.other`)
4. **Optional Short Note Field:** Plain text field (`"Add a short note for the office planner (optional)"`). Required only when reason is `.other`.
5. **Explicit Consultant Confirmation Toggle:**
   - `"I confirm that all accessible site evidence is captured and ready for the office."`
6. **Bottom Buttons:**
   - Primary button (`>= 64 pt`): **`Confirm Force Pass & Submit`** (enabled when confirmation toggle is `true` and note is non-empty if reason is `.other`).
   - Cancel button (`>= 60 pt`): **`Go Back to Checks`**.

### 5.2 Audit Trail Payload

Construct `ForcePassRecord` with:
- `visitId`
- `reason`
- `note`
- `overriddenIssueIds` (every unresolved `issue.id`)
- `confirmedByConsultant = true`
- `createdAt = Date()`

Send via `auditSyncService.completeVisit(visitId:forcePass:)` and update local visit status to `.forcePassed`.

## 6. Completion Confirmation Screen (`AuditSubmittedView.swift`)

Display a clean, unmistakable completion screen after either standard pass or Force Pass:
1. Large icon + title:
   - Standard pass: Green checkmark + `"Audit Sent to Office"`.
   - Force pass: Amber/green shield checkmark + `"Audit Sent with Field Exception"`.
2. Summary card:
   - Address and job types.
   - Total photos and audio notes submitted.
   - Sync status (`"All files synced"` or `"Saved offline — uploads automatically when signal returns"`).
   - If force passed, display the selected `ForcePassReason.label` and note.
3. One primary bottom button (`>= 64 pt`): **`Back to Home`**.

## 7. ViewModel (`AuditReviewViewModel.swift`)

```swift
@MainActor
@Observable
final class AuditReviewViewModel {
    let visitId: String
    private(set) var phase: ReviewPhase = .idle
    private(set) var result: VerificationResult?
    private(set) var errorMessage: String?
    var isShowingForcePassSheet = false
    var selectedForcePassReason: ForcePassReason = .consultantVerified
    var forcePassNote: String = ""
    var forcePassConfirmed = false

    var canConfirmForcePass: Bool {
        forcePassConfirmed && (selectedForcePassReason != .other || !forcePassNote.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
    }

    init(
        visitId: String,
        syncService: AuditSyncService,
        visitRepository: VisitRepository
    )

    func runSubmission(
        checklist: AuditChecklist,
        photos: [CapturedPhoto],
        audioNotes: [AudioNote],
        draftFacts: [OnDeviceDraftFact]
    ) async
    func resolveIssueLocally(issueId: String)
    func confirmStandardFinish() async -> Bool
    func confirmForcePass() async -> Bool
}
```

## 8. Unit Tests (`ios/SiteVisitTests/Review/`)

1. `AuditReviewViewModelTests.swift`:
   - Moves from `.submitting` to `.passed` when backend returns zero blocking issues.
   - Moves to `.actionRequired` and populates `retakeIssues`, `missingIssues`, and `riskAndConflictIssues`.
   - Moves to `.backendUnavailable` on network error without losing data.
   - `canConfirmForcePass` stays `false` until `forcePassConfirmed == true`.
   - `canConfirmForcePass` requires non-empty `forcePassNote` when `selectedForcePassReason == .other`.
   - `confirmForcePass()` sends `ForcePassRecord` containing all unresolved `overriddenIssueIds` and updates visit status to `.forcePassed`.
   - `confirmStandardFinish()` sends `forcePass: nil` and updates visit status to `.submitted`.

## 9. Verification

1. Run `./ios/cli sync && ./ios/cli check && ./ios/cli test`.
2. Capture headless Simulator screenshots:
   - `.build/screenshots/spec05-review-issues.png`
   - `.build/screenshots/spec05-force-pass-sheet.png`
   - `.build/screenshots/spec05-submitted.png`
3. Verify readability, icon+label pairing, and `>= 60 pt` button sizing on all three screens.
