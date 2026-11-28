# Gemma 4 E2B on-device spike (LiteRT-LM Swift) - 45 min

Question: can an iPhone 15 Pro Max run Gemma 4 E2B on the GPU (Metal), take one photo plus a prompt, and return
short JSON in under 8 s per photo without being killed for memory? Go/no-go for on-device extraction.

Nothing here was run (written on Linux without Xcode). Every API detail is tagged.
Tags: [verified: URL] = read in official docs or source. [UNVERIFIED] = not confirmed, test tonight.

Files: `GemmaSpikeApp.swift` (the whole app, one file), this README.

---

## 0. Verified facts (summary)

| Item | Value |
|---|---|
| Swift package URL | `https://github.com/google-ai-edge/LiteRT-LM.git` [verified: https://raw.githubusercontent.com/google-ai-edge/LiteRT-LM/main/samples/ios_and_mac/README.md] |
| Library product | `LiteRTLM` (also `LiteRTLMFoundationModels`, not needed) [verified: https://raw.githubusercontent.com/google-ai-edge/LiteRT-LM/main/Package.swift] |
| Min OS / Xcode | Package: `.iOS(.v15)`, `.macOS(.v12)`, swift-tools 5.9. Sample README: iOS 15+, Xcode 15+. [verified: Package.swift, ios_and_mac README above]. The spike app itself uses PhotosPicker + `onChange(_:_:)` so set its deployment target to iOS 17. |
| Status | Swift API is "Early Preview" [verified: https://github.com/google-ai-edge/LiteRT-LM] |
| Binary | Prebuilt `CLiteRTLM.xcframework.zip` from release `v0.17.1` on main's Package.swift [verified: Package.swift]. Sample README suggests pinning e.g. `0.18.0`, nightly branch also exists [verified: ios_and_mac README]. |
| Load model | `EngineConfig(modelPath:backend:visionBackend:audioBackend:maxNumTokens:cacheDir:...) throws`, `Engine(engineConfig:)` (an `actor`), `try await engine.initialize()` [verified: https://raw.githubusercontent.com/google-ai-edge/LiteRT-LM/main/swift/Config.swift, .../swift/Engine.swift, https://developers.google.com/edge/litert-lm/swift]. Engine docs warn init can take ~10 s or more. |
| GPU (Metal) | `backend: .gpu` [verified: Swift guide, Config.swift]. `.cpu(threadCount:)` is the alternative. |
| Image input | Supported. Needs a multimodal model (Gemma 4) and `visionBackend` set (guide uses `.cpu()` with `backend: .gpu`). Message: `Message(contents: [.imageFile(path), .text(prompt)])`; also `Content.imageData(Data)` [verified: Swift guide + .../swift/Message.swift]. |
| Run | `try await conversation.sendMessage(msg)` returns `Message`, read via `.toString`; streaming: `for try await chunk in conversation.sendMessageStream(msg)`, `chunk.toString` [verified: Swift guide + .../swift/Conversation.swift]. Both accept `maxOutputTokens:` [verified: Conversation.swift]. |
| Conversation | `try await engine.createConversation(with: ConversationConfig?)`; `ConversationConfig(visualTokenBudget: Int32?)` (Gemma 4 options 70/140/280/560/1120) [verified: Config.swift, ExperimentalFlags.swift] |
| Engine-side timing | `ExperimentalFlags.optIntoExperimentalAPIs(); ExperimentalFlags.enableBenchmark = true`, then `conversation.getBenchmarkInfo()` gives `timeToFirstTokenInSecond`, `lastPrefillTokensPerSecond`, `lastDecodeTokenCount`, `lastDecodeTokensPerSecond`, `initTimeInSecond` [verified: .../swift/ExperimentalFlags.swift, Conversation.swift, .../swift/Benchmark.swift] |
| MTP (multi-token prediction) | Yes. Current main: `EngineConfig(speculativeDecodingConfig: SpeculativeDecodingConfig(mode: .on))` (modes `.off/.on/.adaptive`) [verified: Config.swift]. The Swift guide still shows the now-deprecated `ExperimentalFlags.optIntoExperimentalAPIs(); ExperimentalFlags.enableSpeculativeDecoding = true` before creating the Engine and recommends MTP for GPU/Metal [verified: Swift guide; deprecation verified: ExperimentalFlags.swift]. |
| MTP model requirement | HF card: if you downloaded the model before 5 May 2026, re-download it to use speculative decoding [verified: https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm]. |
| Model file | `gemma-4-E2B-it.litertlm`, about 2.58 GB (card lists 2583 MB) [verified: HF card]. Exact repo path of the main file is inferred from the card's wording (the card names it as distinct from the Qualcomm variant): [UNVERIFIED], check the "Files" tab. |
| Google benchmark | iPhone 17 Pro GPU: 2878 prefill tok/s, 56.5 decode tok/s, 0.3 s TTFT, 1450 MB memory. CPU: 25 tok/s, 1.9 s TTFT, 607 MB [verified: HF card]. These are for the iPhone 17 Pro and probably a short text prompt; expect the 15 Pro Max and a photo to be slower. |
| Memory notes | Text-only weight footprint "as low as 0.8 GB"; vision and audio encoders load on demand [verified: HF card]. |

## Not verified (test tonight)

- [UNVERIFIED] Whether the latest tagged release of the package already contains `SpeculativeDecodingConfig` (it is on main; the 0.12-era guide uses the old flag). If Xcode says "extra argument speculativeDecodingConfig", remove that argument from `GemmaSpikeApp.swift` and use the deprecated flag (see the code comment).
- [UNVERIFIED] Streaming chunks are deltas, not cumulative (guide implies deltas).
- [UNVERIFIED] Whether `visionBackend: .gpu` works on iOS (guide only shows `.cpu()`). The app has a toggle. Try CPU first.
- [UNVERIFIED] Whether `.imageFile` accepts HEIC. The app always re-encodes to JPEG, so you will not hit this.
- [UNVERIFIED] Any Google statement on iPhone 15 Pro Max numbers, and on what the model does with German nameplates. Measure.
- [UNVERIFIED] Whether a free Apple ID (Personal Team) can use the Increased Memory Limit capability. Apple DTS says the way to find out is to try it with a Personal Team [verified: https://developer.apple.com/forums/thread/858620]. The entitlement key is `com.apple.developer.kernel.increased-memory-limit`, iOS 15+, "may perform better by exceeding the default app memory limit on supported devices" [verified: https://developer.apple.com/tutorials/data/documentation/bundleresources/entitlements/com.apple.developer.kernel.increased-memory-limit.md]. Neither the LiteRT-LM guide, README nor model card mention any entitlement, so the base case is: no entitlement, stay under the default limit. Only add it if the app is killed.
- [UNVERIFIED] Exact default per-app memory limit of the iPhone 15 Pro Max. The app prints `os_proc_available_memory()` [verified: Apple doc above] so you read the headroom directly.

---

## 1. Steps on the Mac (about 45 min)

### A. Get the model file (start first, it is 2.6 GB)

1. Download on the Mac:
   ```bash
   mkdir -p ~/gemma-spike && cd ~/gemma-spike
   curl -L -o gemma-4-E2B-it.litertlm \
     https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/resolve/main/gemma-4-E2B-it.litertlm
   ls -l gemma-4-E2B-it.litertlm   # expect about 2.58e9 bytes
   ```
   [UNVERIFIED] that this file needs no login. If you get an HTML page or 401/403, accept the model terms on the HF page while logged in, then `pip install -U huggingface_hub && huggingface-cli login && huggingface-cli download litert-community/gemma-4-E2B-it-litert-lm gemma-4-E2B-it.litertlm --local-dir .`.

### B. Create the Xcode project

2. Xcode > File > New > Project > iOS > App. Product name `GemmaSpike`, Interface SwiftUI, Language Swift. Team: your Personal Team (Apple ID). Bundle id something unique, e.g. `com.yourname.gemmaspike`.
3. Target > General > Minimum Deployments: iOS 17.0 (or your phone's iOS if lower than 17; then replace the two-parameter `onChange` in the file with the one-parameter form).
4. Delete the generated `GemmaSpikeApp.swift` and `ContentView.swift` from the project (Move to Trash). Drag in `tools/gemma-spike/GemmaSpikeApp.swift` from this repo (tick "Copy items" and your target). It contains the `@main` entry point.
5. File > Add Package Dependencies... > paste `https://github.com/google-ai-edge/LiteRT-LM.git`. Dependency rule: start with "Up to Next Major Version" from `0.18.0` as the sample README suggests; if resolution fails or the API differs from the file, pick Branch `main`. Add the **LiteRTLM** product to the GemmaSpike target. [verified: ios_and_mac README above]
   - If "no such module LiteRTLM": Target > General > Frameworks, Libraries, and Embedded Content > `+` > LiteRTLM. [verified: same README]
   - If package resolution complains about Git LFS: `GIT_LFS_SKIP_SMUDGE=1 xcodebuild -resolvePackageDependencies -project GemmaSpike.xcodeproj`, then File > Packages > Resolve Package Versions. [verified: same README]
6. Target > Info > add two rows so the model can be copied in through Finder and Files (standard iOS keys, [UNVERIFIED] by Google, this is plain Apple behaviour):
   - `Application supports iTunes file sharing` (`UIFileSharingEnabled`) = YES
   - `Supports opening documents in place` (`LSSupportsOpeningDocumentsInPlace`) = YES
7. Signing & Capabilities: leave as is. Do not add Increased Memory Limit yet.
8. Run in Release, not Debug: Product > Scheme > Edit Scheme > Run > Build Configuration = Release. Also turn off Metal API Validation and GPU frame capture (Run > Diagnostics, Options), or the timings are inflated. [general Xcode practice, UNVERIFIED for this library]
9. Plug in the iPhone, select it as destination, Cmd+R. First time on the phone: Settings > General > VPN & Device Management > trust your developer certificate. Free Apple ID profiles expire after 7 days, which does not matter for tonight.

### C. Put the model on the phone

Options, best first (the app looks in the app's Documents folder first, then the bundle):

- **Finder file sharing (recommended).** After the app has been installed once with step 6 in place: connect iPhone, open Finder, select the iPhone in the sidebar, "Files" tab, drag `gemma-4-E2B-it.litertlm` onto GemmaSpike. About 1 to 3 minutes over USB. [standard Apple behaviour, UNVERIFIED for this size]
- **Xcode container upload.** Xcode > Window > Devices and Simulators > your iPhone > select GemmaSpike under Installed Apps > gear icon > Download/Replace Container... or add the file to the `Documents` folder inside the `.xcappdata` package, then Replace Container. Works for dev builds. [UNVERIFIED]
- **Bundle it.** Drag the file into the Xcode project, tick the target (Build Phases > Copy Bundle Resources if it is not found). This is what Google's sample README does [verified: ios_and_mac README]. Downside: a 2.6 GB app, every rebuild re-copies and re-installs it (slow). Use only if the two above fail.
- Not recommended: AirDrop / iCloud Drive then a document picker. A 2.6 GB copy into the sandbox doubles storage and the app has no picker.

### D. Measure

10. Put 3 to 5 test photos in the phone's Photos (AirDrop them): a German meter cabinet (Zaehlerschrank), a main fuse label, a heater nameplate, a roof, plus one junk photo. Real photos of fake/consented sites only (no real customer data, per CLAUDE.md).
11. In the app: leave MTP off and vision on CPU for the first run. Tap "1. Load model (GPU)". Note `load time`. If it fails, copy the error text verbatim into the table below (that alone is the finding).
12. Tap "2. Pick photo and run". Do the same photo 3 times. Discard run 1 (shader/cache warm-up), average runs 2 and 3.
13. Repeat with: MTP on (kill the app, relaunch, load again; the toggle changes the engine config), and Vision GPU (same, relaunch). One variable at a time.
14. Record the numbers (screen shows all of them; "mem PEAK" is the 100 ms polled maximum of `phys_footprint` [verified: Apple task_vm_info API, standard], "os_proc_available_memory" is the remaining headroom to the app's limit [verified: Apple doc above]).

Results table (fill in):

| Config | Load s | TTFT s (wall) | Total s per photo | Decode tok/s (engine) | Output tokens | Peak MB | Avail MB at end | JSON parses | Facts correct |
|---|---|---|---|---|---|---|---|---|---|
| GPU, vision CPU, MTP off | | | | | | | | | |
| GPU, vision CPU, MTP on | | | | | | | | | |
| GPU, vision GPU, MTP off | | | | | | | | | |

Tuning knobs if too slow (edit `Spike` enum at the top of the file): `imageMaxDimension` (1024 -> 768), `visualTokenBudget` (280 -> 140 or 70; raise to 560 if nameplate text is unreadable), `maxOutputTokens`.

---

## 2. Go / no-go checklist

All four must be true on the iPhone 15 Pro Max, Release build, warm run:

- [ ] Loads on GPU: `Engine.initialize()` returns without error with `backend: .gpu`, and a text+image run completes. (If only the CPU backend works, record CPU numbers; expect a far slower result and likely NO-GO.)
- [ ] Image input works: output demonstrably reflects the photo (right `category` on at least 4 of 5 test photos, e.g. `readable_text` contains real text from the photo, not hallucinated), not just plausible JSON.
- [ ] Speed: total seconds per photo with at most about 100 output tokens is under 8 s (target), average of warm runs. Note the number even if it misses; under 12 s is "maybe, with UX masking".
- [ ] Memory: peak `phys_footprint` stays comfortably under the app limit (`os_proc_available_memory` never near 0 during a run, say more than 1 GB left, and no jetsam kill after 5 consecutive photos). Google's own figure on iPhone 17 Pro is about 1.45 GB for the GPU path [verified: HF card].

Also note (does not decide go/no-go on its own): JSON parses on at least 80% of runs; "unknown" is used instead of guessed values on the junk photo; fact values are correct on photos where the answer is visible.

If memory is the only failure: add Signing & Capabilities > + Capability > Increased Memory Limit (it may not be offered for a Personal Team, [UNVERIFIED]; if it is offered Xcode adds `com.apple.developer.kernel.increased-memory-limit`) and retest.

Decision rule: all four checked = GO (then: try MTP and `visualTokenBudget` for speed, test 20 photos for accuracy). Any of the first three unchecked after the tuning knobs = NO-GO for the demo; memory only = GO-with-caveat.

---

## 3. Fallback if NO-GO: Apple Vision OCR + keyword map

No model, no download, runs in about 100 to 500 ms per photo, German text recognition on device. Apple's `VNRecognizeTextRequest` with `recognitionLanguages = ["de-DE"]` (de-DE support for the accurate level is [UNVERIFIED] on your iOS version; check `VNRecognizeTextRequest.supportedRecognitionLanguages` at runtime).

```swift
import Vision

func ocr(_ cgImage: CGImage) throws -> [String] {
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["de-DE"]
    req.usesLanguageCorrection = false   // part numbers, "B16", "35A" get mangled by correction
    try VNImageRequestHandler(cgImage: cgImage).perform([req])
    return (req.results ?? []).compactMap { $0.topCandidates(1).first?.string }
}
```

Keyword map (lowercased, applied to the joined OCR lines), then send only the categorised result plus text to the backend Gemini step for the real extraction:

| Signal in OCR text | Result |
|---|---|
| `zaehler`, `zähler`, `kwh`, `ferraris`, `eht`, `vde 0603` | category `meter_cabinet` |
| `neozed`, `d02`, `diazed`, `d01`, `schmelzeinsatz` | `meter_cabinet.fuse_type = screw` |
| `ls-schalter`, `b16`, `c16`, `b25`, `sls`, `selektiv`, `leitungsschutz` | `meter_cabinet.fuse_type = breaker` |
| `hak`, `hausanschluss`, number followed by `a` near `nh`/`sicherung` (regex `\b(35|50|63|80|100|125)\s?a\b`) | `house_connection.main_fuse_a = <number>` |
| year pattern `\b(19[5-9]\d|20[0-2]\d)\b` on a type plate | `meter_cabinet.age_class` bucket (pre_1990, 1990_2010, post_2010); unknown if none |
| `typ`, `nennleistung`, `kw`, `baujahr`, `vaillant`, `viessmann`, `buderus`, `wolf` | category `heater_nameplate` |
| no hit | category `other`, everything `unknown` |

Photo triage and free-space judgement (needs actual vision) stay with the cloud Gemini call in `app/`; on-device OCR then only pre-fills facts and `readable_text`.

---

## 4. Report-back template

Paste into the team chat / `docs/DECISIONS.md` (one line): `Gemma E2B on-device: GO|NO-GO, <s> s/photo, peak <MB> MB, <config>, <date>`. Attach the filled results table and any verbatim error text.
