# Spec 03: Active Audit Capture (Camera, Audio, Auto Mode, and Manual Mode)

**Wave:** 3A (Requires Specs 01, 02, 04, and 06)
**Branch:** `feat/ios-audit-capture`
**Owned Paths:** `ios/SiteVisit/Features/Capture/`, `ios/SiteVisit/Services/Camera/`, `ios/SiteVisit/Services/Audio/`, `ios/project.config.json`
**Dependencies:** Spec 01, Spec 02, Spec 04 (`AutoCaptureCoordinator`), Spec 06 (`OfflineQueueService`, `ChecklistService`)

## 1. Goal

Build the active audit capture experience opened when the consultant taps `"Start House Audit"`.
Provide a simple camera and audio recording interface with two switchable modes — **Auto** and **Manual** — backed by one persistent job-type checklist and one shared submission flow.

## 2. Mode Comparison

| Capability | Auto Mode (Free Walkthrough + Local AI) | Manual Mode (Checklist-Guided) |
|---|---|---|
| **Primary surface** | Full-screen live camera + audio bar | Grouped walking-order checklist zones and slots |
| **Auto-capture** | Local AI recognizes needed objects in frame (meter, heat pump, roof, fuse box) and snaps crisp photos automatically | Optional sharpness guide inside slot camera; consultant controls capture |
| **Manual photo capture** | Consultant can tap the shutter anytime for extra shots | Consultant taps any photo slot to capture or retake |
| **Text and choice inputs** | Available via quick note sheet or by switching to Manual | Directly inline on each checklist slot |
| **Audio recording** | One-tap record button on camera bar (continuous walkthrough narration) | One-tap audio note per zone or visit |
| **Checklist state** | Same persistent checklist updates live as AI assigns photos | Same persistent checklist shown item-by-item |
| **Completion** | Tap **`Submit Audit`** to run backend verification | Tap **`Submit Audit`** to run backend verification |

## 3. Shared Persistent Session (`AuditSessionViewModel.swift`)

One `@MainActor @Observable` ViewModel owns the active visit session so switching between `Auto` and `Manual` loses zero photos, audio notes, or answers.

```swift
@MainActor
@Observable
final class AuditSessionViewModel {
    let visitId: String
    var mode: CaptureMode
    private(set) var checklist: AuditChecklist
    private(set) var capturedPhotos: [CapturedPhoto] = []
    private(set) var audioNotes: [AudioNote] = []
    private(set) var draftFacts: [OnDeviceDraftFact] = []
    private(set) var activeAlertMessage: String?
    private(set) var aiBannerText: String = "Point camera at meter, heating, or roof"
    private(set) var aiState: CaptureCoachUIState = .scanning
    private(set) var isRecordingAudio = false
    private(set) var audioDurationSeconds: TimeInterval = 0
    private(set) var audioMeterLevel: Float = 0
    private(set) var activeSlotForCamera: ChecklistSlot?
    private(set) var pendingPreviewPhoto: (data: Data, slotId: String?)?

    var canSubmit: Bool {
        !capturedPhotos.isEmpty || !audioNotes.isEmpty || checklist.completedRequiredCount > 0
    }

    func switchMode(to newMode: CaptureMode)
    func handleAutoCapturedPhoto(jpegData: Data, category: EquipmentCategory, sharpness: Double, facts: [OnDeviceDraftFact]) async
    func captureManualPhoto(jpegData: Data, for slotId: String?) async
    func confirmPendingPhoto() async
    func discardPendingPhoto()
    func toggleAudioRecording(zoneId: String?, slotId: String?) async
    func updateChoice(slotId: String, choice: String) async
    func updateNumber(slotId: String, value: Double?) async
    func updateText(slotId: String, text: String) async
    func skipSlot(slotId: String, reason: String) async
    func addQuickTextNote(_ text: String, zoneId: String?) async
}
```

Persistence rules:
1. Write every captured JPEG photo and `.m4a` audio file to local storage first via `OfflineQueueService` with a client UUID.
2. Save the updated `AuditChecklist` to local storage after every photo, answer, skip, or audio note.
3. Attach `OnDeviceDraftFact` entries returned by Spec 04 to `draftFacts` with `isValidated = false`.

## 4. Persistent Top Navigation Bar

Show the same top bar in both modes (tab bar stays hidden):
1. Left: **`Save & Exit`** button (returns to `ObjectDetailView`; draft stays saved on device).
2. Center: **`Auto | Manual`** high-contrast segmented control (`height >= 44 pt`, bold text).
3. Right: **Checklist Progress Pill** (for example `6 / 15`) that opens a read-only quick overview sheet when tapped in Auto mode.

## 5. Auto Mode UI (`AutoCaptureView.swift`)

Keep the screen clean and readable in sunlight and dark basements:

1. **Full-Bleed Live Camera Viewfinder:**
   - Displays `AVCaptureVideoPreviewLayer` from `CameraService`.
   - On Simulator (no physical camera), shows a clear dark placeholder canvas with a prominent **`Pick Demo Photo`** button so demos and UI tests work cleanly.
2. **High-Contrast Solid Top AI Banner (Never Transparent Glass):**
   - Solid white or status-tinted card (`#FFFFFF`, `#FEF3C7`, `#DCFCE7`, `#FEE2E2`) below the top bar.
   - Displays real-time feedback from Spec 04:
     - `Scanning`: `"Scanning — point at meter cabinet, heat pump, or roof"`
     - `Detected + Hold Still`: `"Meter Cabinet detected — Hold still"`
     - `Auto-Captured`: `"Saved: Meter Cabinet"` (green badge + gentle haptic feedback)
     - `Trigger Alert`: `"Possible asbestos roof — capture close-up of roof edge"` (amber/red badge)
     - `Camera Lost`: `"Camera feed interrupted — tap to retry"`
3. **Top-Right Utility Controls:**
   - **Torch Toggle** button (`flashlight.on.fill` / `flashlight.off.fill`, `48 pt x 48 pt`) for dark basements.
   - **Auto-Snap Toggle** pill (`AI Auto-Snap: ON/OFF`) so the consultant can pause automatic snapping if needed.
   - **Demo Photo** button (visible in Simulator or when `Mock Mode` is active in Settings).
4. **Captured Filmstrip (Above Bottom Controls):**
   - Horizontal strip of rounded `56 pt` photo thumbnails with category badge (`Meter`, `Roof`, `Heating`, `Extra`).
   - Tapping a thumbnail opens a simple viewer allowing deletion or slot reassignment.
5. **Bottom Control Deck (Thumb Zone, Solid Dark or White Surface):**
   - Left (`>= 60 pt`): **Audio Record Toggle** (Tap-to-Start / Tap-to-Stop per `ADR-007`). When recording, show pulsing red dot, live timer (`00:14`), and compact waveform bar.
   - Center (`72 pt` circle): **Manual Shutter Button** (captures immediately even if AI does not auto-snap).
   - Right (`>= 60 pt`): **`Submit Audit`** primary blue button (shows count badge of captured items; opens `AppRoute.auditReview(visitId:)`).

## 6. Manual Mode UI (`ManualChecklistView.swift`)

Guide the consultant cleanly through every slot of the fetched job-type checklist:

1. **Zone Sections in Walking Order:**
   - Group slots by `ChecklistZone` (for example `Arrival & Exterior`, `Roof`, `Basement & Electrical`, `Heating & Hot Water`, `Outdoor Unit`).
   - Display zone header with completion count (`3 / 4 done`) and a **`Record Zone Audio Note`** button (`>= 60 pt` tap target).
2. **Slot Cards (`ReonicAccentCard`):**
   - Show slot title, plain-English prompt, `Required` badge (when `slot.required == true`), and `StatusBadge` (`Pending`, `Captured`, `Skipped`, `Retake Needed`).
   - **Photo Slot:**
     - Shows captured photo thumbnails when present.
     - Primary button (`>= 60 pt`): **`Take Photo`** (or **`Add / Retake Photo`**). Opens `SlotCameraSheet` bound to `slot.id` + `PhotoPreviewView` (`Use Photo` / `Retake`).
     - Secondary button: **`Cannot Capture`** -> opens quick skip-reason sheet (`Room locked`, `Not installed`, `Unsafe access`, `Homeowner absent`, `Other`).
   - **Choice Slot:**
     - Wrapping high-contrast option buttons (`height >= 52 pt`) matching `slot.choices`.
   - **Number Slot:**
     - Large numeric input field with unit label (for example `cm`, `A`, `year`) and decimal/number keypad.
   - **Freetext / Audio Slot:**
     - Multiline text field + inline **`Record Audio Note`** button using `WaveformCard`.
3. **Visit Audio & Text Notes Section:**
   - List all recorded `AudioNote` cards (timestamp, duration, playback button, transcript preview if available) and allow adding an extra note anytime.
4. **Sticky Bottom Primary CTA:**
   - Full-width **`Submit Audit`** (`ReonicPrimaryButton`, `>= 64 pt`) showing summary (`"Submit Audit (12 photos, 2 notes)"`).
   - Navigates to `AppRoute.auditReview(visitId:)`.

## 7. Camera and Audio Services (`Services/Camera/` & `Services/Audio/`)

### 7.1 `CameraService.swift`
1. Use `AVCaptureSession` with rear wide camera and `AVCaptureVideoDataOutput` configured to `kCVPixelFormatType_420YpCbCr8BiPlanarFullRange` (required by Spec 04 `Sharpness` and `LumaSample`).
2. Run all `AVCaptureSession` configuration and sample buffer callbacks on one dedicated serial `DispatchQueue(label: "com.reonic.sitevisit.camera")`.
3. Never retain `CMSampleBuffer` or `CVPixelBuffer` beyond the callback; copy JPEG bytes immediately before dispatching to Spec 04 or disk storage.
4. Provide `setTorch(enabled: Bool)` and handle `AVCaptureSession.wasInterruptedNotification` cleanly.
5. Provide `MockCameraService` for Simulator and unit tests.

### 7.2 `AudioRecorderService.swift`
1. Configure `AVAudioSession` once with category `.playAndRecord`, options `[.defaultToSpeaker, .allowBluetooth]` so recording and optional speech coaching do not conflict.
2. Record `.m4a` (`kAudioFormatMPEG4AAC`, 16 kHz mono) to app local storage with client UUID filename.
3. Publish `isRecording`, `elapsedSeconds`, and normalized `meterLevel` (`0.0...1.0`) every `100 ms`.
4. Notify `FrameGate.speechStarted(at:)` (Spec 04) when recording starts so Auto Mode increases frame-evaluation rate while the consultant speaks.
5. Provide `MockAudioRecorderService` for Simulator and unit tests.

## 8. Permission Configuration (`ios/project.config.json`)

Add these keys to `info_plist_keys` in `ios/project.config.json` and run `./ios/cli sync`:

```json
{
  "NSCameraUsageDescription": "Site Visit needs camera access to capture roof, meter cabinet, and heating photos during your visit.",
  "NSMicrophoneUsageDescription": "Site Visit needs microphone access to record voice notes and walkthrough observations.",
  "NSLocalNetworkUsageDescription": "Site Visit connects to your local Reonic backend server on the same network."
}
```

## 9. Unit Tests (`ios/SiteVisitTests/Capture/`)

1. `AuditSessionViewModelTests.swift`:
   - Switching between `.auto` and `.manual` preserves all photos, audio notes, answers, and checklist state.
   - `handleAutoCapturedPhoto` assigns the photo to the matching pending checklist slot, marks the slot `.captured`, appends `draftFacts` with `isValidated == false`, and persists locally.
   - `handleAutoCapturedPhoto` stores the photo as an uncategorized extra photo when no matching pending slot exists.
   - `captureManualPhoto` + `confirmPendingPhoto` updates the exact slot and enqueues an offline upload job.
   - `skipSlot` sets `status = .skipped` and stores `skipReason`.
   - `toggleAudioRecording` starts and stops recording, appends an `AudioNote`, and persists locally.
   - `canSubmit` returns `false` when nothing is captured and `true` once a photo, audio note, or answer exists.

## 10. Verification

1. Run `./ios/cli sync && ./ios/cli check && ./ios/cli test`.
2. Capture headless Simulator screenshots of Auto Mode and Manual Mode:
   - `.build/screenshots/spec03-auto-mode.png`
   - `.build/screenshots/spec03-manual-mode.png`
3. Inspect screenshots to verify top mode switch, AI status banner, `>= 60 pt` buttons, and bottom `Submit Audit` CTA.
