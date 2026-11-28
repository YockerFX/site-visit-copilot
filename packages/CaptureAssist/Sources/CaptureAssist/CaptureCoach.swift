// Ported from Matteomio16/AI-vision-duo core/processors.py
// (blur_threshold, camera_off_after_s and the "tell the user the camera is gone"
// honesty rule from VideoGate._set_camera_state). The state machine itself is
// new: the source only flagged `is_blurry` on a saved photo and told an LLM.

import Foundation

public enum CaptureState: String, Equatable, Sendable {
    case idle
    case aiming
    case holdStill
    case sharp
    case saved
    case cameraLost
}

public struct CoachPhrases: Equatable, Sendable {
    public var holdStill = "Ruhig halten"
    public var sharp = "Scharf"
    public var saved = "Gespeichert"
    public var cameraLost = "Kamera ist aus"
    public var cameraBack = "Kamera ist wieder da"
    public init() {}
}

public struct CoachConfig: Equatable, Sendable {
    /// Variance-of-Laplacian below this counts as blurry. config.py: blur_threshold = 65.0.
    /// It was tuned in the Python project on a Gemini Live stream, scored on a luma
    /// image downscaled to roughly 160 px on the short side (Sharpness.autoStride).
    /// Score with the same stride here, and re-tune on real meter-cabinet scenes:
    /// the value depends on resolution, stride, lens and scene texture.
    public var blurThreshold: Double
    /// Mean abs diff (0...255) above which the scene counts as moving.
    /// config.py: motion_threshold = 16.0.
    public var motionThreshold: Double
    /// No frame for longer than this means camera lost. config.py: camera_off_after_s = 4.0.
    public var cameraOffAfter: TimeInterval
    /// Consecutive sharp and still evaluated frames before "Scharf". New, not in the source.
    public var minGoodFrames: Int
    /// How long the state must stay "sharp" before "Gespeichert". New, not in the source.
    public var saveAfter: TimeInterval
    /// The same phrase for the same state is not spoken again within this time.
    public var minPhraseInterval: TimeInterval

    public init(
        blurThreshold: Double = 65.0,
        motionThreshold: Double = 16.0,
        cameraOffAfter: TimeInterval = 4.0,
        minGoodFrames: Int = 2,
        saveAfter: TimeInterval = 1.0,
        minPhraseInterval: TimeInterval = 4.0
    ) {
        self.blurThreshold = blurThreshold
        self.motionThreshold = motionThreshold
        self.cameraOffAfter = cameraOffAfter
        self.minGoodFrames = minGoodFrames
        self.saveAfter = saveAfter
        self.minPhraseInterval = minPhraseInterval
    }
}

public struct CaptureUpdate: Equatable {
    public let previous: CaptureState
    public let state: CaptureState
    /// German phrase to speak, or nil if the state change should stay silent
    /// (debounced, or a state without a phrase).
    public let phrase: String?
    public let timestamp: TimeInterval
}

/// idle -> aiming -> holdStill <-> sharp -> saved, plus cameraLost.
///
/// Not thread-safe: call every method from one queue (the video output queue),
/// including `tick()`. Hop to the main queue inside `onUpdate`.
///
/// Feed it: `noteFrameArrived()` for every camera frame, `ingest(...)` for frames
/// the FrameGate let through, `tick()` from a ~1 Hz timer (no frames arrive when
/// the camera is gone, so frames alone cannot detect it).
/// On `.saved`, read the photo from the SharpFrameBuffer; add each evaluated frame
/// to the buffer before calling `ingest` so the buffer is current.
public final class CaptureCoach {
    public private(set) var state: CaptureState = .idle
    public var onUpdate: ((CaptureUpdate) -> Void)?

    public let config: CoachConfig
    public let phrases: CoachPhrases
    private let clock: TimeSource

    private var lastFrameAt: TimeInterval = 0
    private var goodFrames = 0
    private var sharpSince: TimeInterval?
    private var lastSpoken: [CaptureState: TimeInterval] = [:]

    public init(
        config: CoachConfig = CoachConfig(),
        phrases: CoachPhrases = CoachPhrases(),
        clock: @escaping TimeSource = SystemClock.now
    ) {
        self.config = config
        self.phrases = phrases
        self.clock = clock
    }

    /// Begin a new capture (e.g. a new photo slot). Clears debounce memory.
    @discardableResult
    public func start(at now: TimeInterval? = nil) -> CaptureUpdate {
        let t = now ?? clock()
        goodFrames = 0
        sharpSince = nil
        lastSpoken.removeAll()
        lastFrameAt = t
        return transition(to: .aiming, phrase: nil, at: t)
    }

    /// Back to idle without a phrase.
    @discardableResult
    public func stop(at now: TimeInterval? = nil) -> CaptureUpdate {
        goodFrames = 0
        sharpSince = nil
        return transition(to: .idle, phrase: nil, at: now ?? clock())
    }

    /// Call for every camera frame, evaluated or not. Keeps the camera-lost timer
    /// honest and recovers from `.cameraLost`.
    @discardableResult
    public func noteFrameArrived(at now: TimeInterval? = nil) -> CaptureUpdate? {
        let t = now ?? clock()
        lastFrameAt = t
        return recoverIfLost(at: t)
    }

    /// Call for each frame the gate passed. `motion` is the gate's value (nil = unknown).
    @discardableResult
    public func ingest(score: Double, motion: Double?, at now: TimeInterval? = nil) -> CaptureUpdate? {
        let t = now ?? clock()
        lastFrameAt = t
        if let recovered = recoverIfLost(at: t) { return recovered }
        guard state == .aiming || state == .holdStill || state == .sharp else { return nil }

        let isGood = score >= config.blurThreshold && (motion ?? 0) <= config.motionThreshold
        goodFrames = isGood ? goodFrames + 1 : 0

        switch state {
        case .aiming, .holdStill:
            if isGood && goodFrames >= config.minGoodFrames {
                sharpSince = t
                return transition(to: .sharp, phrase: phrases.sharp, at: t)
            }
            if !isGood && state == .aiming {
                return transition(to: .holdStill, phrase: phrases.holdStill, at: t)
            }
            return nil
        case .sharp:
            if !isGood {
                sharpSince = nil
                return transition(to: .holdStill, phrase: phrases.holdStill, at: t)
            }
            if let since = sharpSince, t - since >= config.saveAfter {
                return transition(to: .saved, phrase: phrases.saved, at: t)
            }
            return nil
        default:
            return nil
        }
    }

    /// Call about once per second. Reports `.cameraLost` when no frame arrived
    /// for more than `cameraOffAfter`. Always spoken (never debounced).
    @discardableResult
    public func tick(at now: TimeInterval? = nil) -> CaptureUpdate? {
        let t = now ?? clock()
        guard state == .aiming || state == .holdStill || state == .sharp else { return nil }
        guard t - lastFrameAt > config.cameraOffAfter else { return nil }
        goodFrames = 0
        sharpSince = nil
        return transition(to: .cameraLost, phrase: phrases.cameraLost, at: t, debounce: false)
    }

    private func recoverIfLost(at t: TimeInterval) -> CaptureUpdate? {
        guard state == .cameraLost else { return nil }
        goodFrames = 0
        sharpSince = nil
        return transition(to: .aiming, phrase: phrases.cameraBack, at: t)
    }

    private func transition(
        to new: CaptureState,
        phrase: String?,
        at t: TimeInterval,
        debounce: Bool = true
    ) -> CaptureUpdate {
        let previous = state
        var spoken: String?
        if let phrase = phrase {
            let recent = lastSpoken[new].map { t - $0 < config.minPhraseInterval } ?? false
            if !debounce || !recent {
                spoken = phrase
                lastSpoken[new] = t
            }
        }
        state = new
        let update = CaptureUpdate(previous: previous, state: new, phrase: spoken, timestamp: t)
        onUpdate?(update)
        return update
    }
}
