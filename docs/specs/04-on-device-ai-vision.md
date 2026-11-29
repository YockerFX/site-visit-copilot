# Spec 04: On-Device Local AI Vision and Auto-Capture Engine

**Wave:** 2B (Runs in parallel with Specs 02 and 06)
**Branch:** `feat/ios-on-device-ai`
**Owned Paths:** `ios/SiteVisit/Services/CaptureAssist/`, `ios/SiteVisit/Services/OnDeviceAI/`
**Dependencies:** Spec 01 (`Models/`, `Services/Protocols/OnDeviceVisionService.swift`)

## 1. Goal

Build the local on-device vision pipeline that runs inside the camera viewfinder with zero network dependency.
The engine must:
1. Measure live camera frame sharpness, motion, and camera-feed health at low CPU cost.
2. Recognize target house equipment in frame (meter cabinets, main fuse labels, heating systems, heat pumps, roofs, house connection boxes).
3. Automatically trigger photo capture when a needed target is recognized in a crisp, steady frame.
4. Extract untrusted draft facts (`source = "on_device"`, `validated = false`) and run local trigger rules for immediate on-site warnings.

## 2. Source Provenance (`site-visit-copilot`, Branch `origin/ai-layer/foundation`)

This specification integrates and adapts four reference artifacts from the sibling repository `../reonic/site-visit-copilot` on branch `origin/ai-layer/foundation`:

| Reference Path (`origin/ai-layer/foundation`) | Role in `SiteVisit` iOS App |
|---|---|
| `packages/CaptureAssist/Sources/CaptureAssist/{Sharpness,FrameGate,SharpFrameBuffer,CaptureCoach}.swift` | Ported directly into `Services/CaptureAssist/` as **Stage 1** (pure Swift + `CoreVideo`, zero dependencies). |
| `tools/gemma-spike/{GemmaSpikeApp.swift,README.md}` | Blueprint for **Stage 2 Engine A** (`GemmaLiteRTVisionEngine`) running `gemma-4-E2B-it.litertlm` via `LiteRT-LM` behind `#if canImport(LiteRTLM)`. |
| `docs/research/VISION_LAYER_OPTION.md` | Adaptive `0.75 / 1.5 fps` gating, 3 s best-frame buffer, and camera-state honesty rules. |
| `app/forms/trigger_rules_v1.json` | Deterministic local rule engine (`TriggerRuleEvaluator`) for immediate offline risk prompts. |

## 3. Two-Stage On-Device Architecture

```mermaid
flowchart LR
    CAM["AVCaptureVideoDataOutput (420f/420v)"] --> FG["Stage 1A: FrameGate (0.75 / 1.5 fps)"]
    CAM --> CC_ALIVE["CaptureCoach.noteFrameArrived"]
    FG -->|"evaluate == true"| SHARP["Stage 1B: Sharpness (Laplacian Y-Plane)"]
    SHARP --> BUF["Stage 1C: SharpFrameBuffer (3.0 s JPEG)"]
    SHARP --> CC["Stage 1D: CaptureCoach State Machine"]
    BUF -->|"Steady & Sharp Candidate"| VLM["Stage 2: OnDeviceVisionService"]
    VLM --> ENG_A["Gemma 4 E2B (LiteRT-LM GPU, opt-in)"]
    VLM --> ENG_B["Apple Vision OCR + Keyword Classifier (default)"]
    VLM --> ENG_C["MockVisionService (Simulator / tests)"]
    VLM --> COORD["AutoCaptureCoordinator (Slot Match + Cooldown)"]
    COORD -->|"Auto-Snap Trigger"| SESSION["AuditSessionViewModel"]
    COORD --> RULES["TriggerRuleEvaluator (trigger_rules_v1)"]
    RULES -->|"Immediate On-Site Alert"| SESSION
```

## 4. Stage 1: Real-Time Frame Quality and Auto-Shutter (`Services/CaptureAssist/`)

Port the four pure-Swift files from `origin/ai-layer/foundation:packages/CaptureAssist/Sources/CaptureAssist/` into `ios/SiteVisit/Services/CaptureAssist/` with English default phrases (`ADR-008`) and optional German preset.

### 4.1 Components and Parameters

| File | Type | Exact Defaults and Rules |
|---|---|---|
| `Sharpness.swift` | `Sharpness`, `PixelBufferLuma` | 4-neighbor discrete Laplacian variance on 8-bit grayscale buffer. `autoStride(width:height:targetShortSide: 160)`. `CVPixelBuffer` Y-plane adapter accepts only `420f` / `420v`. |
| `FrameGate.swift` | `FrameGate`, `FrameGateConfig`, `LumaSample` | `baselineFPS = 0.75`, `burstFPS = 1.5`, `burstDuration = 8.0 s`, `motionThreshold = 16.0` (mean abs diff `0...255` on `targetShortSide = 32` grid). Expose `speechStarted(at:)` so voice recording triggers burst mode. |
| `SharpFrameBuffer.swift` | `SharpFrameBuffer<Payload>` | Rolling `window = 3.0 s`. Keeps exactly one best-scoring payload. Store encoded JPEG `Data`, never retain `CVPixelBuffer`. |
| `CaptureCoach.swift` | `CaptureCoach`, `CoachConfig`, `CoachPhrases`, `CaptureState` | States: `idle -> aiming -> holdStill <-> sharp -> saved` + `cameraLost`. Defaults: `blurThreshold = 65.0`, `motionThreshold = 16.0`, `cameraOffAfter = 4.0 s`, `minGoodFrames = 2`, `saveAfter = 1.0 s`, `minPhraseInterval = 4.0 s`. |

### 4.2 Default English Coaching Phrases (`ADR-008`)

```swift
struct CoachPhrases: Equatable, Sendable {
    var holdStill = "Hold still"
    var sharp = "Clear"
    var saved = "Saved"
    var cameraLost = "Camera feed lost"
    var cameraBack = "Camera ready"

    static let german = CoachPhrases(
        holdStill: "Ruhig halten",
        sharp: "Scharf",
        saved: "Gespeichert",
        cameraLost: "Kamera ist aus",
        cameraBack: "Kamera ist wieder da"
    )
}
```

### 4.3 Threading and Timestamp Contract

1. Run `FrameGate`, `Sharpness`, `SharpFrameBuffer`, and `CaptureCoach` strictly on one serial video output queue.
2. Pass one consistent host clock (`CACurrentMediaTime()` or `CMSampleBuffer` presentation timestamp) to `noteFrameArrived(at:)`, `decide(sample:at:)`, `add(_:score:at:)`, `ingest(score:motion:at:)`, and the `1.0 s` `tick(at:)` timer.
3. Dispatch all `onUpdate` callbacks to `@MainActor` before mutating UI state.
4. Stop and reset the coach on `AVCaptureSession.wasInterruptedNotification` and restart when the interruption ends.

## 5. Stage 2: Pluggable Semantic Recognition (`Services/OnDeviceAI/`)

### 5.1 Unified Output Contract (`VisionRecognitionResult.swift`)

```swift
import Foundation

struct VisionRecognitionResult: Equatable, Sendable {
    let category: EquipmentCategory
    let confidence: Double // 0.0...1.0
    let draftFacts: [OnDeviceDraftFact]
    let readableText: [String]
    let latencyMilliseconds: Int
    let engineName: String
}
```

All engines implement `OnDeviceVisionService` (from Spec 01) and return `VisionRecognitionResult`.

### 5.2 Engine A: Gemma 4 E2B via LiteRT-LM (`GemmaLiteRTVisionEngine.swift`)

Implement behind `#if canImport(LiteRTLM)` per `ADR-010` so the project compiles cleanly without third-party dependencies in Simulator and CI, while physical-device builds that add the `LiteRT-LM` SPM package activate Gemma automatically.

#### Technical Specification (Verified against `origin/ai-layer/foundation:tools/gemma-spike/`)

| Setting | Value | Notes |
|---|---|---|
| **SPM Package** | `https://github.com/google-ai-edge/LiteRT-LM.git` (product `LiteRTLM`) | Opt-in on physical device build; not required for default build |
| **Model File** | `gemma-4-E2B-it.litertlm` (~2.58 GB) | Look up in app `Documents/` first, then `Bundle.main` |
| **Engine Backend** | `backend: .gpu` (Metal), `visionBackend: .cpu()` (configurable `.gpu`) | Use `.cpu()` vision backend as default per Google Swift guide |
| **Token Budgets** | `maxNumTokens = 2048`, `visualTokenBudget = 280`, `maxOutputTokens = 128` | Gemma 4 allowed visual budgets: `70, 140, 280, 560, 1120` |
| **Image Preprocessing** | Downscale longest side to `1024 px`, encode JPEG quality `0.85` | Pass via `.imageFile(tempURL.path)` or `.imageData(jpeg)` |
| **Conversation Scope** | Fresh `engine.createConversation(with:)` per frame | Prevents KV-cache accumulation across photos |
| **Speculative Decoding** | Optional MTP (`SpeculativeDecodingConfig(mode: .on)`) | Off by default until benchmarked on target device |

#### Prompt and Strict JSON Schema

Send this exact prompt with `[.imageFile(jpegURL.path), .text(prompt)]`:

```text
You are inspecting one photo taken during a site visit for a German solar PV / heat pump installation.
Return ONLY a single JSON object, no markdown, no commentary, in exactly this shape:
{"category": "<meter_cabinet|main_fuse_label|house_connection_box|heater_nameplate|heating_system|heat_pump|roof|roof_closeup|outdoor_unit|other>",
 "confidence": <0..1>,
 "facts": [{"key": "<key>", "value": "<value>", "confidence": <0..1>}],
 "readable_text": ["<text visible in the photo>"]}

Allowed fact keys and values:
- meter_cabinet.age_class: pre_1990 | 1990_2010 | post_2010 | unknown
- meter_cabinet.fuse_type: screw | breaker | unknown
- meter_cabinet.free_space: yes | no | unknown
- house_connection.main_fuse_a: a number (amperes) or unknown
- roof.material: tile | fibre_cement | corrugated_cement | metal | flat_bitumen | unknown
- heating.type: gas | oil | heat_pump | electric | unknown

Rules: Only include facts clearly visible in the photo. Answer "unknown" instead of guessing.
Put short visible labels, brand names, and ratings into readable_text.
```

#### Memory and Go/No-Go Guardrails

1. Measure resident memory using `task_vm_info_data_t.phys_footprint` and headroom using `os_proc_available_memory()`.
2. Refuse to load or run Gemma when `os_proc_available_memory() < 1_073_741_824` (1 GB); fall back automatically to **Engine B (Apple Vision OCR)** and log the fallback reason.
3. Strip optional ```` ```json ```` markdown fences before decoding JSON; discard any fact key or enum value outside the allowed vocabulary above.
4. Target warm inference latency: `< 8.0 s` per frame (max acceptable with UX masking: `< 12.0 s`).
5. Run only one Gemma inference at a time (drop incoming frames while busy).

### 5.3 Engine B: Apple Vision OCR + Keyword Classifier (`AppleVisionOCREngine.swift`) — Built-In Default

Zero external dependencies, zero model download, `100–500 ms` per frame on device and Simulator.

1. Run `VNRecognizeTextRequest` with:
   - `recognitionLevel = .accurate`
   - `recognitionLanguages = ["de-DE", "en-US"]` (filtered against `supportedRecognitionLanguages()` at runtime)
   - `usesLanguageCorrection = false` (preserves codes like `B16`, `D02`, `35A`, `NH00`)
2. Also run `VNClassifyImageRequest` (optional secondary signal for roofs, outdoor units, and interior equipment when no text is visible).
3. Apply this deterministic keyword and regex classification table to the lowercased OCR lines:

| OCR Signal (Case-Insensitive / Regex) | Category | Draft Fact Emitted (`isValidated = false`) |
|---|---|---|
| `zähler`, `zaehler`, `kwh`, `ferraris`, `eht`, `vde 0603`, `meter` | `.meterCabinet` | — |
| `neozed`, `d02`, `diazed`, `d01`, `schmelzeinsatz` | `.meterCabinet` | `meter_cabinet.fuse_type = "screw"` |
| `ls-schalter`, `b16`, `c16`, `b25`, `sls`, `selektiv`, `leitungsschutz` | `.meterCabinet` | `meter_cabinet.fuse_type = "breaker"` |
| `hak`, `hausanschluss`, `\b(35\|50\|63\|80\|100\|125)\s?a\b` near `nh`/`sicherung`/`hak` | `.mainFuseLabel` | `house_connection.main_fuse_a = "<number>"` |
| `vaillant`, `viessmann`, `buderus`, `wolf`, `stiebel`, `daikin`, `bosch`, `typ`, `nennleistung`, `baujahr`, `\b\d{1,2}\s?kw\b` | `.heaterNameplate` | `heating.type` (if brand/fuel matched) |
| `wärmepumpe`, `waermepumpe`, `heat pump`, `r290`, `r32`, `cop` | `.heatPump` | `heating.type = "heat_pump"` |
| Year `\b(19[5-9]\d\|20[0-2]\d)\b` on meter cabinet photo | (keep category) | `meter_cabinet.age_class = pre_1990 \| 1990_2010 \| post_2010` |
| `VNClassifyImageRequest` matches `roof`, `shingle`, `tile`, `chimney` (conf `>= 0.55`) | `.roofOverview` | — |
| No match | `.other` | None |

### 5.4 Engine C: Mock Vision Engine (`MockOnDeviceVisionEngine.swift`)

Deterministic engine used in unit tests, Simulator runs, and Test Panel `Mock` mode:
- Cycles through pending `targetCategory` values from the active `AuditChecklist` (or matches demo photo filename keywords such as `meter`, `roof`, `asbestos`, `heating`, `hak`, `hp`) and returns realistic `VisionRecognitionResult` payloads within `150 ms`.

### 5.5 Engine Router (`OnDeviceVisionRouter.swift`)

Selects the active engine based on `OnDeviceAIEnginePreference`:
1. `.auto`: Use `GemmaLiteRTVisionEngine` if `LiteRTLM` is compiled in, `gemma-4-E2B-it.litertlm` exists on disk, and `os_proc_available_memory() >= 1 GB`; otherwise use `AppleVisionOCREngine`.
2. `.gemmaLiteRT`: Attempt Gemma; fall back to `AppleVisionOCREngine` with a non-blocking status message if unavailable.
3. `.appleVisionOCR`: Always use `AppleVisionOCREngine`.
4. `.mock`: Always use `MockOnDeviceVisionEngine`.

## 6. Auto-Capture Coordinator (`AutoCaptureCoordinator.swift`)

Connects Stage 1 (`CaptureAssist`) and Stage 2 (`OnDeviceVisionService`) to automatically snap photos in **Auto Mode**:

1. Accept gated frames from `CameraService` on the video queue.
2. Feed every frame to `CaptureCoach.noteFrameArrived(at:)`.
3. Feed gated frames to `Sharpness` -> `SharpFrameBuffer` -> `CaptureCoach.ingest(score:motion:at:)`.
4. When `CaptureCoach` reaches `.sharp` (or `.saved`) and Stage 2 is not busy:
   - Take the sharpest JPEG from `SharpFrameBuffer.best()`.
   - Run `visionService.analyze(jpegData:activeChecklist:)`.
5. Auto-capture fires when ALL four conditions hold:
   - `autoSnapEnabled == true`.
   - `result.category != .other` and `result.confidence >= 0.60`.
   - The active `AuditChecklist` contains at least one `.pending` or `.retakeNeeded` photo slot matching `result.category`.
   - Per-category cooldown (`6.0 s`) has elapsed since the last auto-capture for that category.
6. When auto-capture fires:
   - Emit `AutoCaptureEvent.captured(jpegData, slotId, category, sharpness, draftFacts)`.
   - Reset `CaptureCoach` back to `.aiming` so the consultant can walk to the next object without tapping anything.
   - Evaluate `TriggerRuleEvaluator` on the combined draft facts and emit any immediate on-site follow-up alert.

## 7. On-Device Trigger Rule Evaluator (`TriggerRuleEvaluator.swift`)

Evaluate the deterministic rules from `origin/ai-layer/foundation:app/forms/trigger_rules_v1.json` locally on device:

| Rule ID | Condition (`when`, all must hold) | On-Site Alert Prompt | Target Slot |
|---|---|---|---|
| `asbestos_suspicion` | `building.year < 1993` AND `roof.material in ["fibre_cement", "corrugated_cement"]` | `"Possible asbestos roof. Take a close-up photo of the roof edge."` | `roof_edge_closeup` |
| `main_fuse_unreadable` | `house_connection.main_fuse_label_captured == true` AND `house_connection.main_fuse_a` missing | `"Main fuse rating is unreadable. Take a sharper close-up."` | `main_fuse_label` |
| `old_meter_cabinet` | `meter_cabinet.age_class == "pre_1990"` | `"Old meter cabinet detected. Capture interior and top space."` | `meter_cabinet_interior` |

Rules:
1. Support operators: `lt`, `lte`, `gt`, `gte`, `eq`, `neq`, `in`, `missing`, `present`.
2. Deduplicate fired alerts by `rule.id` per visit so the consultant sees each alert once unless cleared.

## 8. Untrusted Draft and Security Rules

1. Tag every fact emitted on device with `isValidated = false` and `source = "on_device"`.
2. Never mark a checklist answer as server-verified from on-device inference alone; always send draft facts in `SyncBatch.draft_facts` for independent cloud validation.
3. Never store API keys or cloud credentials in `Services/OnDeviceAI/`.
4. Never persist temporary downscaled inference JPEGs after `analyze(...)` completes; delete temporary files immediately.

## 9. Unit Tests (`ios/SiteVisitTests/CaptureAssist/` & `OnDeviceAI/`)

1. `SharpnessTests.swift`: Uniform flat image scores `0`; sharp high-contrast step/checkerboard scores above threshold; invalid dimensions return `0`; `autoStride` matches `max(1, min(w, h) / 160)`.
2. `FrameGateTests.swift`: Throttles to `0.75 fps` baseline; enters `1.5 fps` burst on motion `> 16.0` or `speechStarted(at:)`; does not extend an active burst.
3. `SharpFrameBufferTests.swift`: Keeps highest-scoring frame inside `3.0 s` window; expires stale frames outside window.
4. `CaptureCoachTests.swift`: Verifies `idle -> aiming -> holdStill -> sharp -> saved`, `cameraLost` after `4.0 s` without frames, recovery to `aiming`, and `4.0 s` phrase debounce.
5. `AppleVisionOCREngineTests.swift`: Tests deterministic keyword/regex parser (`"Zähler NEOZED D02 1978"` -> `.meterCabinet` + `fuse_type = screw` + `age_class = pre_1990`; `"HAK NH00 63A"` -> `.mainFuseLabel` + `main_fuse_a = 63`; `"Vaillant 18 kW"` -> `.heaterNameplate`).
6. `GemmaResponseParserTests.swift`: Parses clean JSON and ```` ```json ```` fenced output; drops unknown keys and invalid enum values; returns `.other` on malformed output.
7. `AutoCaptureCoordinatorTests.swift`: Triggers auto-capture when sharp + matching pending slot + confidence `>= 0.60`; blocks duplicate captures during `6.0 s` cooldown; ignores categories with no pending slot.
8. `TriggerRuleEvaluatorTests.swift`: Fires `asbestos_suspicion`, `main_fuse_unreadable`, and `old_meter_cabinet` on matching fact sets and stays silent on modern clean houses (`year >= 2010`).

## 10. Verification

1. Run `./ios/cli sync && ./ios/cli check && ./ios/cli test`.
2. Confirm all `CaptureAssistTests` and `OnDeviceAITests` pass on Simulator with zero network and zero third-party packages.
