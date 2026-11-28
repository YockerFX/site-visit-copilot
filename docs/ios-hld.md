# iOS App Research and High-Level Design (HLD)

**Target Platform:** Native iOS 17+ (SwiftUI, Swift 5.9+, AVFoundation, Network)  
**Architecture Pattern:** Simple MVVM using SwiftUI `@Observable`  
**Visual Baseline:** Existing Reonic iOS App (`https://apps.apple.com/de/app/reonic/id6723856245`)  
**Primary User:** Field technician ("Uwe, 60", non-technical, working outdoors in sun glare and dark basements)  
**Purpose of This Document:** Align on UI style, screens, simple MVVM architecture, data flows, and open questions before breaking the app into individual screen and feature specs.

---

## 1. Visual Research: Reonic iOS App UI Analysis

To make the copilot feel like a natural extension of Reonic (not an unrelated prototype), we match Reonic's clean visual identity from the App Store screenshots while keeping every interaction simple and large enough for a 60-year-old field worker.

### Reonic Design Tokens We Adopt

| Element | Observed Reonic Style | Token / Value for SwiftUI |
|---|---|---|
| **Background Canvas** | Clean pure white and very light gray | `#FFFFFF` (cards), `#F8F9FA` (page/input surfaces) |
| **Primary Action Blue** | Vivid royal blue pill buttons and FAB | `#2563EB` with `#FFFFFF` bold text/icon |
| **Accent Indigo** | Left agenda stripe, checked boxes, audio waveform bars, `"NOW"` pill | `#4338CA` (foreground), `#EEF2FF` (soft tint pill) |
| **Card Surfaces** | Flat white cards, subtle hairline border, generous padding | Corner radius `14 pt`, 1 pt border `#E5E7EB` |
| **Primary and Muted Text** | Crisp near-black titles, cool gray subtitles | `#111827` (primary), `#6B7280` (secondary) |
| **4-Domain Pastel Bar** | Signature Reonic horizontal bar split by energy system | Solar Yellow `#FEF3C7`, Battery Mint `#DCFCE7`, Electrical Blue `#DBEAFE`, Heat Pump Rose `#FEE2E2` |
| **Photo Upload Slots** | Dashed gray rounded rectangle with soft indigo `+` icon or upload glyph | Dashed `1.5 pt` `#D1D5DB`, corner radius `12 pt` |
| **Recording / Alert Red** | Live recording dot and high-risk alerts | `#DC2626` (foreground), `#FEE2E2` (soft tint) |
| **Warning Amber** | Medium risk or photo retake guidance | `#D97706` (foreground), `#FEF3C7` (soft tint) |
| **Success Green** | Completed capture slot and verified state | `#16A34A` (foreground), `#DCFCE7` (soft tint) |

### Reusable Reonic Patterns Mapped to Our Copilot

- **From `Start` screen:** Clean `"Good morning, Uwe"` header with circular avatar, stacked Agenda cards with a left vertical blue accent bar and `"NOW"` pill badge, and a clean top sync status pill.
- **From `Workbook` screen:** Uppercase small section labels, the signature 4-part pastel domain bar (reused to show job scope and progress across Roof, Electrical, Heating, and Outdoor), icon-prefixed list rows with count badges, and full-width bright blue primary action buttons.
- **From `Dokumentation` screen:** Rounded square photo thumbnails with clear status icons, full-width dashed `"Add Photo"` / `"Add Extra Photo"` buttons, and soft gray chat-style note cards with timestamp and initials for voice transcripts and house history.
- **From `Feature Cards` screen:** The **`Meeting-Assistent`** card (white card, live red recording dot, pale gray box with indigo vertical equalizer bars, monospace timer) becomes our **Voice Copilot Recorder**. The appointment notification banner card inspires our **5-Minute House Brief** watch-out alerts.

### Field-Worker Accessibility Rules (Keeping Reonic's Look)

- **Large Touch Targets:** Minimum button height `60 pt`. Main camera shutter and voice button `68-72 pt`, placed in the lower thumb zone.
- **Outdoor Readability:** Base body font `17-18 pt` (`SF Pro`), bold `20 pt` button labels, high contrast (`#111827` on `#FFFFFF`), no transparent glass panels over busy camera backgrounds.
- **Dynamic Type:** Layouts stack cleanly up to Dynamic Type XXL without clipping text.
- **Zero Hidden Gestures:** Never require swipe-to-delete or hidden long-press. Every action has a visible, labeled button.
- **Icon + Label Together:** Never indicate a risk, conflict, or pass state with color alone.

---

## 2. Screen Map and User Flow

The app follows one clear linear path from opening today's visit to sending verified evidence to the office. Secondary flows (extra photo, voice note, history timeline) open as clean sheets so the technician never gets lost in nested menus.

```mermaid
flowchart TD
    Visits["Today's Visits (Reonic Start Style)"] --> Brief["House Brief (5-Minute Onboarding)"]
    Brief --> History["Past Visit History Sheet"]
    Brief --> Hub["Visit Capture List (4 Walking Areas)"]

    Hub --> Camera["Guided Camera Screen (Overlay + Torch + Demo Picker)"]
    Hub --> Voice["Voice Copilot Sheet (Reonic Waveform Card)"]
    Hub --> Extra["Extra Photo Capture"]
    Hub --> Check["Before You Leave Check (On-Site AI Results)"]

    Camera --> Preview["Photo Preview (Use or Retake)"]
    Preview --> Hub
    Extra --> Hub
    Voice --> Hub

    Check --> FollowUp["Targeted Follow-Up Camera or Voice"]
    FollowUp --> Check
    Check --> Sent["Visit Sent Confirmation"]
    Sent --> Visits
```

### Screen Inventory (Ready for Per-Screen Specs)

| Screen | Reonic Visual Reference | Main Purpose | Primary ViewModel |
|---|---|---|---|
| **Today's Visits** | `Start` screen (Agenda cards + avatar) | Pick today's visit with one tap; show offline sync badge | `VisitListViewModel` |
| **House Brief** | `Workbook` pastel bar + Alert banner | 5-minute onboarding: job scope, 3-bullet summary, watch-outs, pinned photos, one big `"Start Visit"` button | `HouseBriefViewModel` |
| **Past History Sheet** | `Dokumentation` chat-bubble notes | Optional read-only timeline of past visit notes and resolved risks | `HouseBriefViewModel` |
| **Visit Capture List** | `Workbook` grouped rows + `Dokumentation` thumbnails | Show walking-order areas (Roof, Electrical, Heating, Outdoor), slot progress, `"Add Extra Photo"`, Voice button, and `"Check Before Leaving"` CTA | `CaptureFlowViewModel` |
| **Guided Camera** | Full-screen viewfinder + high-contrast top banner | Snap a photo for the active slot with simple instruction, framing guide, torch toggle, and Demo Photo picker | `CameraViewModel` |
| **Photo Preview** | Full-screen image + 2 huge bottom buttons | Confirm `"Use Photo"` or tap `"Retake"` right after capture | `CameraViewModel` |
| **Voice Copilot Sheet** | `Meeting-Assistent` waveform card | Record a voice note (Tap-to-Start / Tap-to-Stop), see live transcript, hear spoken copilot reply on what is still missing | `VoiceCopilotViewModel` |
| **Before You Leave Check** | `Workbook` CTA + Alert cards | Show fast AI results: bad photo retakes, missing required slots, risk-triggered follow-up shots, voice-vs-photo conflicts, or `"Skip with Reason"` | `FollowUpViewModel` |
| **Visit Sent Confirmation** | Clean Reonic summary card | Confirm data is sent (or queued safely offline) and return to Today's Visits | `FollowUpViewModel` |

---

## 3. Simple MVVM Architecture

We use modern, lightweight SwiftUI MVVM for iOS 17+ (`@Observable` macro, `NavigationStack`, `async/await`). Every layer stays small and easy to test or mock in isolation.

```mermaid
flowchart LR
    subgraph UI["Views (SwiftUI + Reonic Design System)"]
        V1["Today's Visits View"]
        V2["House Brief View"]
        V3["Capture List & Follow-Up Views"]
        V4["Guided Camera & Voice Views"]
    end

    subgraph VM["ViewModels (@MainActor @Observable)"]
        VM1["VisitListViewModel"]
        VM2["HouseBriefViewModel"]
        VM3["CaptureFlowViewModel & FollowUpViewModel"]
        VM4["CameraViewModel & VoiceCopilotViewModel"]
    end

    subgraph SVC["Services (Protocol-Backed)"]
        API["VisitAPIService (HTTP / JSON / Multipart)"]
        QUEUE["OfflineQueueService (Disk + NWPathMonitor)"]
        CAM["CameraService (AVCaptureSession + Torch)"]
        VOICE["VoiceService (Audio Capture + Playback)"]
        DEMO["DemoAssetService (Bundled Stage Photos)"]
    end

    subgraph EXT["External & Device Storage"]
        BACKEND["FastAPI Backend (Gemini + Gradium + Rules)"]
        DISK["iPhone Local Storage (Photos + Queue JSON)"]
    end

    V1 --> VM1
    V2 --> VM2
    V3 --> VM3
    V4 --> VM4

    VM1 --> API
    VM1 --> QUEUE
    VM2 --> API
    VM3 --> API
    VM3 --> QUEUE
    VM4 --> CAM
    VM4 --> VOICE
    VM4 --> DEMO

    QUEUE --> DISK
    QUEUE --> API
    VOICE --> API
    API --> BACKEND
```

### Key Architecture Rules

1. **Zero Business Logic in Views:** SwiftUI Views only render state from their ViewModel and forward button taps.
2. **Zero API Keys on Device:** The iOS app never talks directly to Gemini, Gradium, or ClickHouse. It talks only to our FastAPI backend.
3. **Protocol-Backed Services:** Every service sits behind a small Swift protocol so every screen works in Xcode Previews and can switch to local mock mode instantly if venue Wi-Fi fails.
4. **Zero Third-Party Dependencies (Unless Proven Necessary):** Built purely on Apple frameworks (`SwiftUI`, `Observation`, `AVFoundation`, `PhotosUI`, `Network`, `Foundation`) to keep builds fast and avoid dependency breaks during the hackathon.
5. **Local-First Capture Safety:** Every snapped photo and recorded voice note is written to local disk first with a client UUID, then pushed by `OfflineQueueService` so a dark basement with no reception never loses data.

### Proposed Xcode Folder Layout

Matches the repo boundary in `CLAUDE.md` (`ios/SiteVisit/**`) and keeps Voice isolated cleanly for parallel work:

```text
ios/SiteVisit/
├── App/
│   ├── SiteVisitApp.swift          # App entry point, dependency container
│   ├── AppRouter.swift             # Simple typed NavigationStack router
│   └── AppConfig.swift             # Backend base URL + demo/mock toggle
├── DesignSystem/
│   ├── ReonicTheme.swift           # Colors, typography, corner radii, spacing
│   ├── ReonicComponents.swift      # Accent card, pastel bar, dashed button, big CTA
│   └── WaveformView.swift          # Reonic Meeting-Assistent audio bar graphic
├── Models/
│   ├── VisitModels.swift           # Visit, HouseBrief, TimelineEvent
│   ├── CaptureModels.swift         # WalkingArea, CaptureSlot, CapturedPhoto, SkipReason
│   ├── EvaluationModels.swift      # EvaluationResult, RiskFlag, ConflictItem
│   └── QueueModels.swift           # PendingUploadJob, SyncState
├── Services/
│   ├── VisitAPIService.swift       # REST client + multipart upload + mock impl
│   ├── OfflineQueueService.swift   # Disk storage + JSON manifest + NWPathMonitor
│   ├── CameraService.swift         # AVCaptureSession + torch control
│   ├── VoiceService.swift          # Audio recording, upload/stream, TTS playback
│   └── DemoAssetService.swift      # Loads bundled demo photos for stage runs
├── Features/
│   ├── Visits/                     # VisitListView + VisitListViewModel
│   ├── Brief/                      # HouseBriefView + HistorySheet + HouseBriefViewModel
│   ├── Capture/                    # CaptureListView + GuidedCameraView + ViewModels
│   ├── Voice/                      # VoiceCopilotSheet + VoiceCopilotViewModel
│   └── FollowUp/                   # BeforeYouLeaveView + VisitSentView + FollowUpViewModel
└── Resources/
    └── DemoPhotos/                 # Bundled demo visit photos (fallback for stage demo)
```

---

## 4. Core Interaction and State Flows

### End-to-End Capture, Voice, and On-Site Follow-Up Sequence

```mermaid
sequenceDiagram
    actor Tech as Technician (Uwe)
    participant App as iOS App (SwiftUI MVVM)
    participant Queue as Offline Queue (Disk)
    participant API as FastAPI Backend

    Tech->>App: Opens Today's Visit and reads House Brief
    App->>API: GET visit details, brief, and capture list
    API-->>App: Returns brief and walking-order capture slots

    Tech->>App: Snaps photo for Meter Cabinet slot
    App->>Queue: Save photo with client UUID
    Queue->>API: POST photo multipart upload
    API-->>App: Photo triage OK (or quality warning)

    Tech->>App: Taps Voice Copilot and speaks note
    App->>API: Send voice audio (STT + fact check + TTS reply)
    API-->>App: Transcript text + spoken audio reply ("Still missing: main house box")
    App-->>Tech: Plays spoken reply and shows transcript bubble

    Tech->>App: Taps "Check Before Leaving"
    App->>API: GET visit evaluation (missing, quality, risks, conflicts)
    API-->>App: Returns follow-up items (retake glare photo, snap main box)
    App-->>Tech: Shows plain-English Follow-Up list

    Tech->>App: Snaps follow-up photo
    App->>Queue: Save follow-up photo
    Queue->>API: POST follow-up photo
    API-->>App: Updated evaluation (all required checks clear)

    Tech->>App: Taps "Send Visit to Office"
    App->>API: Mark visit submitted
    App-->>Tech: Shows "Visit Sent" confirmation
```

### Capture Slot Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> CapturedLocally : Photo taken or demo photo picked
    Pending --> SkippedWithReason : Technician taps Cannot Capture

    CapturedLocally --> Uploading : Network available
    CapturedLocally --> QueuedOffline : No signal in basement
    QueuedOffline --> Uploading : Signal returns

    Uploading --> CheckingAI : Upload succeeded
    Uploading --> QueuedOffline : Network error (auto retry)

    CheckingAI --> Accepted : Photo clear and matched
    CheckingAI --> RetakeNeeded : Blur, glare, finger, or closed cover
    CheckingAI --> FollowUpNeeded : Risk or voice conflict needs detail shot

    RetakeNeeded --> CapturedLocally : Technician retakes photo
    FollowUpNeeded --> CapturedLocally : Technician adds detail photo
```

### Offline Queue Lifecycle

```mermaid
stateDiagram-v2
    [*] --> IdleSynced
    IdleSynced --> PendingLocal : New photo or note saved locally
    PendingLocal --> Uploading : Online (NWPathMonitor)
    PendingLocal --> WaitingForSignal : Offline

    WaitingForSignal --> Uploading : Signal restored
    Uploading --> IdleSynced : All jobs uploaded
    Uploading --> RetryScheduled : Temporary server or Wi-Fi error
    RetryScheduled --> Uploading : Backoff timer or manual Sync tap
```

---

## 5. Module Breakdown (How to Split Into Individual Specs Next)

Once this HLD is approved, each item below becomes a focused, independent spec that one developer or agent can build cleanly:

1. **Spec: Reonic Design System and Accessibility Components**
   - Build reusable SwiftUI tokens and components (`ReonicAccentCard`, `EnergyDomainBar`, `DashedUploadButton`, `ReonicPrimaryButton`, `NoteBubbleCard`, `WaveformCard`, `SyncStatusBadge`) enforcing `>= 60 pt` buttons and Dynamic Type XXL.
2. **Spec: Today's Visits and 5-Minute House Brief**
   - Build `VisitListView`, `HouseBriefView`, and `HistorySheet`. Support both first-time visits (scope + homeowner notes) and returning visits (3-bullet brief, watch-out pills, 4 to 6 pinned location photos, timeline).
3. **Spec: Walking-Order Capture List and Extra Photos**
   - Build `CaptureListView` grouped into 4 physical areas (*Outside and Roof*, *Basement and Electrical*, *Heating Room*, *Outdoor Heat Pump Area*). Show slot thumbnails, status chips, `"Add Extra Photo"`, and `"Cannot Capture"` skip flow with spoken or quick-pick reason.
4. **Spec: Guided Camera and Demo Photo Picker**
   - Build `CameraService` (`AVCaptureSession`), live high-contrast slot banner, subtle framing overlay, large torch button, huge shutter button, `PhotoPreviewView`, and a `"Demo Photo"` sheet bundling curated test photos for stage demos without a real roof.
5. **Spec: Voice Copilot and Notes**
   - Build `VoiceCopilotSheet` using the Reonic `Meeting-Assistent` waveform style. Support Tap-to-Start / Tap-to-Stop recording, audio upload or streaming to FastAPI, transcript display, and automatic playback of the short spoken copilot reply.
6. **Spec: Before-You-Leave Check and Follow-Up Screen**
   - Build `BeforeYouLeaveView` showing 4 clear grouped buckets: *Photos to Retake*, *Still Missing*, *Risk Follow-Up Shots*, and *Confirm Conflicts*. Tapping any item launches the exact camera or voice action needed and refreshes status live.
7. **Spec: Offline Upload Queue and API Client**
   - Build `VisitAPIService` (real + mock implementation) and `OfflineQueueService` (local disk persistence, client UUID idempotency, `NWPathMonitor` auto-sync, visible queue counter).

---

## 6. Backend API Contract Alignment

Current routes in `docs/API.md` and Issue `#1` cover core visit CRUD and uploads. To support the full iOS experience cleanly, the mobile and backend tracks should agree on these small additions:

| Need on iOS | Current `docs/API.md` / Issue `#1` | Small Addition Needed |
|---|---|---|
| Load today's visits | `GET /api/visits` | Include summary fields: address, homeowner name, time window, system tags (PV / Battery / HP), and status |
| Load 5-Minute House Brief | Not defined yet | Add `brief` object on `GET /api/visits/{id}` (bullets, watch-outs, pinned photo URLs, past timeline) |
| Load walking-order Capture List | Raw Reonic `schema.json` only | Expose a simplified `capture_slots[]` array on `GET /api/visits/{id}` (slot id, area, plain instruction, required flag, framing hint) so iOS stays schema-agnostic |
| Idempotent photo upload + slot hint | `POST /api/visits/{id}/photos` | Accept optional `client_photo_id` (deduplicate offline retries) and `slot_id` (guided capture hint; empty for Extra Photos) |
| Skip inaccessible slot | Not defined yet | Accept `POST /api/visits/{id}/slots/{slot_id}/skip` with `{reason}` |
| Voice note + spoken copilot reply | `POST /api/visits/{id}/notes` (Issue `#1`) / WS proxy (Issue `#7`) | Confirm whether MVP uses single HTTP audio upload returning `{transcript, reply_text, reply_audio_url}` or live WebSocket streaming |
| Submit visit to office | Not defined yet | Add `POST /api/visits/{id}/submit` to move visit state from `in_progress` to `submitted` |

---

## 7. Open Questions (Decide Before Writing Screen Specs)

### Product and UX Decisions

1. **App UI Language (English vs. German):**
   - The hackathon Reonic checklist and transcripts are in English, while the real Reonic App Store screenshots, Uwe's persona, and Issue `#7` (`Hausanschlusskasten` STT test) lean German.
   - **Decision needed:** Should the iOS app UI labels and voice replies be English, German, or switchable?
2. **Bottom Tab Bar vs. Pure Linear Flow:**
   - Reonic's real iOS app uses a 5-tab bar (`Start`, `Kalender`, `Aufgaben`, `Projekte`, `Mehr`).
   - **Decision needed:** Should we display a lightweight Reonic-style tab bar on the Home screen only (hiding it once Uwe enters a visit), or omit the tab bar completely so Uwe has zero distractions?
3. **Voice Button Interaction (Tap-to-Toggle vs. Hold-to-Talk):**
   - Issue `#7` describes holding a button to talk, while senior field-UX research recommends **Tap-to-Start / Tap-to-Stop** (easier with work gloves or stiff hands).
   - **Decision needed:** Lock Tap-to-Start / Tap-to-Stop as primary (with clear pulsing red `"Recording - Tap to Stop"` bar)?
4. **5-Minute Brief Demo Data:**
   - **Decision needed:** For the main demo visit ("Lindenweg 7"), should the House Brief show a *first-time visit* (scope + booking notes) or a *returning/pre-informed house* (watch-out pills + pinned notes) to showcase technician onboarding?

### Technical and API Decisions

5. **Where Capture List Mapping Lives:**
   - **Decision needed:** Confirm that the FastAPI backend converts the Reonic checklist JSON into walking-order `capture_slots[]`, rather than duplicating checklist parsing logic in Swift.
6. **Voice Transport for Day 1 MVP:**
   - **Decision needed:** Should we ship simple record-and-upload (`AVAudioRecorder` -> `POST /api/visits/{id}/notes` -> play returned TTS audio) first for a rock-solid demo path, and layer real-time WebSocket PCM streaming (`AVAudioEngine` -> FastAPI -> Gradium) on top once the walking skeleton is green?
7. **Live Updates Mechanism on iOS:**
   - **Decision needed:** Should the `Before You Leave` screen receive updates via SSE (`GET /api/visits/{id}/events`), or simple 2-second polling while active (simpler and more resilient on unstable venue Wi-Fi)?
8. **iPhone-to-Backend Connectivity on Stage:**
   - **Decision needed:** Will the demo iPhone connect to the backend laptop over a local personal hotspot (with an editable Server URL in a hidden long-press dev settings sheet) or via a public HTTPS tunnel?

### Environment and Build Setup

9. **Xcode Installation and Free Apple ID Provisioning:**
   - Note: This Mac currently has macOS Command Line Tools installed, not full `Xcode.app`.
   - **Decision needed:** Which team Mac will build and sign `ios/SiteVisit.xcodeproj`, which physical iPhone will mirror via QuickTime on stage, and can we run a 10-minute signing test immediately (before building UI)?
10. **Demo Photo Set Trigger:**
    - **Decision needed:** Keep a subtle `"Demo"` button in the top-right corner of the Guided Camera screen so the presenter can show the live camera + torch, then inject realistic bundled photos (asbestos roof, wooden fuse box, blurry shot) during the live 2-minute stage demo?
