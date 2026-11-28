# CaptureAssist

Offline, model-free capture assist for the iOS app. Uwe points the phone at the meter
cabinet; the app says "Ruhig halten" while the picture is blurry or moving, then
"Scharf" and "Gespeichert" once it has kept the sharpest frame from a short rolling
window. If the camera feed disappears it says "Kamera ist aus".

Ported from Matteomio16/AI-vision-duo `core/processors.py` and `core/config.py`
(VideoGate, Laplacian blur scoring, sharp-frame buffer, camera-state honesty).
Swift 5.9, iOS 17 / macOS 14, Foundation only (CoreVideo adapter behind
`#if canImport(CoreVideo)`), no dependencies, no network, no model.

NOTE: this was written without a Swift compiler. First step on the Mac:
`swift test` in this directory (see "Check first" at the end).

## Pieces

| File | Role |
|---|---|
| `Sharpness.swift` | variance of Laplacian on an 8-bit grayscale buffer, optional stride; CVPixelBuffer Y-plane adapter |
| `FrameGate.swift` | baseline / burst rate; burst on motion or `speechStarted(at:)`; `LumaSample` thumbnail for the motion check |
| `SharpFrameBuffer.swift` | best-scoring payload within a time window (generic) |
| `CaptureCoach.swift` | state machine, German phrases, debounce, camera lost |

States: `idle -> aiming -> holdStill <-> sharp -> saved`, plus `cameraLost`
(reachable from aiming, holdStill, sharp; recovers to `aiming`). `saved` is terminal
until `start()` is called for the next photo slot.

## Wiring in the app

All camera-queue work runs on one serial queue (the one given to
`setSampleBufferDelegate`). Do not touch the coach from other queues.

```swift
import AVFoundation
import CaptureAssist

final class CaptureAssistant: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate {
    private let gate = FrameGate()           // see "Rates" below for capture-mode values
    private let buffer = SharpFrameBuffer<Data>(window: 3.0)
    private let coach = CaptureCoach()
    private let speech = AVSpeechSynthesizer()
    private var timer: DispatchSourceTimer?
    var onSaved: ((Data, Double) -> Void)?   // JPEG data, score

    func begin(queue: DispatchQueue) {
        coach.onUpdate = { [weak self] update in
            guard let self = self else { return }
            if let phrase = update.phrase { DispatchQueue.main.async { self.say(phrase) } }
            if update.state == .saved, let best = self.buffer.best() {
                let data = best.payload, score = best.score
                DispatchQueue.main.async { self.onSaved?(data, score) }
            }
        }
        coach.start()
        buffer.reset()
        let t = DispatchSource.makeTimerSource(queue: queue)
        t.schedule(deadline: .now() + 1, repeating: 1.0)
        t.setEventHandler { [weak self] in self?.coach.tick() }
        t.resume()
        timer = t
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer,
                       from connection: AVCaptureConnection) {
        guard let pixels = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
        let now = CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(sampleBuffer))
        coach.noteFrameArrived(at: now)                       // every frame: camera-lost timer
        let decision = gate.decide(sample: LumaSample(pixelBuffer: pixels), at: now)
        guard decision.evaluate,
              let score = Sharpness.varianceOfLaplacian(pixelBuffer: pixels) else { return }
        if let jpeg = makeJPEG(from: pixels) {                // copy; never retain the CVPixelBuffer
            buffer.add(jpeg, score: score, at: now)
        }
        coach.ingest(score: score, motion: decision.motion, at: now)
    }

    private func say(_ text: String) {
        speech.stopSpeaking(at: .immediate)                   // newest phrase wins
        let u = AVSpeechUtterance(string: text)
        u.voice = AVSpeechSynthesisVoice(language: "de-DE")
        speech.speak(u)
    }
}
```

Timestamps: pass the same time base to the gate, buffer and coach. The sample buffer
presentation timestamp and `ProcessInfo.systemUptime` (the default clock for
`tick()`) are both host-clock based on iOS, but if in doubt pass `at:` everywhere,
including from the timer (`coach.tick(at: CACurrentMediaTime())`).

Set the video output to a bi-planar 4:2:0 format, otherwise the CVPixelBuffer
adapters return nil:
`output.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarFullRange]`.

Audio: the push-to-talk notes need `.playAndRecord`. Configure the audio session once
for that, otherwise `AVSpeechSynthesizer` and recording fight each other. The same
`speechStarted(at:)` hook on the gate is for the push-to-talk button (burst while the
user dictates a note).

Camera interruptions (phone call, app backgrounded) are also worth forwarding
(`AVCaptureSession.wasInterruptedNotification`): not required, the 4 s timer catches
them, but it makes the phrase come sooner.

## Thresholds

| Name | Default | Source |
|---|---|---|
| `blurThreshold` | 65.0 | config.py `blur_threshold` |
| `motionThreshold` | 16.0 | config.py `motion_threshold` |
| `cameraOffAfter` | 4.0 s | config.py `camera_off_after_s` |
| `FrameGateConfig.baselineFPS` | 0.75 | config.py `target_fps` |
| `FrameGateConfig.burstFPS` | 1.5 | config.py `burst_fps` |
| `FrameGateConfig.burstDuration` | 8.0 s | config.py `burst_duration_s` |
| `SharpFrameBuffer.window` | 3.0 s | config.py `sharp_window_s` |
| `minGoodFrames` | 2 | new (avoid one lucky frame saying "Scharf") |
| `saveAfter` | 1.0 s | new (time in `sharp` before "Gespeichert") |
| `minPhraseInterval` | 4.0 s | new (debounce per state) |

Blur threshold: variance of the 4-neighbour Laplacian on 0...255 luma. Below it a
frame counts as blurry. The Python value was tuned on a webcam stream scored on a
~160 px short side (stride `min(w,h)/160`), so score with `Sharpness.autoStride`
(the default of the CVPixelBuffer adapter) to stay comparable, and re-tune on real
iPhone photos of meter cabinets: the number depends on resolution, stride, lens and
how textured the scene is. Plain walls always score low, so a dark, empty cabinet can
read as "blurry"; log scores in the first field test.

Motion: the Python code compared every 173rd byte of the RGB buffer. Here it is the
mean absolute difference of a ~32 px-short-side luma grid against the last frame the
gate passed (not the last frame that arrived), so the same 16.0 is a starting point,
not a verified equivalent.

## Rates

The Python defaults (0.75 fps baseline, 1.5 fps burst) are cost throttles for a live
LLM, not for a local score. At 0.75 fps the "Scharf" beat takes about 3 to 4 s
(two good frames plus `saveAfter`). For the demo build a capture-mode gate, for
example `FrameGateConfig(baselineFPS: 5, burstFPS: 10)`. Scoring a downscaled Y plane
is cheap; the JPEG copy per evaluated frame is the expensive part, so if it shows up
in a profile, only copy when the score beats `buffer.best()?.score`.

## Intentionally not ported

- Pipecat `FrameProcessor` plumbing, `LLMRunFrame`, the `[system note: camera feed ...]`
  messages to a model. There is no model here; the coach speaks to the user instead.
- Audio frames as the clock for camera-off detection. Replaced by `tick()` on a timer
  (the iOS app has no always-on audio stream in this flow).
- `capture_evidence_photo`, `CapturedPhoto`, JPEG encoding, file naming, SessionStore
  logging, loguru logging, frame counters.
- RGB/RGBA/PIL conversion and the "latest frame" fallback when the best frame is
  stale. On iOS the input is the Y plane; if `best()` is nil the app should simply
  keep coaching rather than save a stale frame.
- Prime-stride byte sampling (173) for motion; replaced by a regular grid.

Behaviour kept: replace-if-expired-or-better (`>=`) single-slot buffer, burst not
extended while running, motion measured against the last passed frame, 4 s camera-off
rule. Behaviour added: the coach state machine, German phrases, debounce, recovery
phrase "Kamera ist wieder da".

## Check first when compiling on the Mac

1. `swift test` in `packages/CaptureAssist`: syntax and types (nothing here has
   been compiled).
2. `Sharpness.swift` CoreVideo block: `withLuma` generic closure inference and the
   `LumaSample?? ` unwrapping in `init?(pixelBuffer:)`.
3. On device, log `Sharpness.varianceOfLaplacian(pixelBuffer:)` for a sharp and a
   blurred meter cabinet and set `blurThreshold` from those numbers.
4. Confirm the capture output really delivers 420f/420v (else adapters return nil and
   nothing is scored).
5. Confirm the `AVSpeechSynthesizer` / recording audio-session setup does not mute the
   phrases while the mic is armed.
