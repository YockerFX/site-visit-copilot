import Foundation

enum CaptureState: String, Equatable, Sendable {
    case idle
    case aiming
    case holdStill
    case sharp
    case saved
    case cameraLost
}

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

struct CoachConfig: Equatable, Sendable {
    var blurThreshold: Double
    var motionThreshold: Double
    var cameraOffAfter: TimeInterval
    var minGoodFrames: Int
    var saveAfter: TimeInterval
    var minPhraseInterval: TimeInterval

    init(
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

struct CaptureUpdate: Equatable, Sendable {
    let previous: CaptureState
    let state: CaptureState
    let phrase: String?
    let timestamp: TimeInterval
}

/// idle -> aiming -> holdStill <-> sharp -> saved, plus cameraLost.
/// Call strictly from one serial video output queue.
final class CaptureCoach {
    private(set) var state: CaptureState = .idle
    var onUpdate: ((CaptureUpdate) -> Void)?

    let config: CoachConfig
    let phrases: CoachPhrases
    private let clock: TimeSource

    private var lastFrameAt: TimeInterval = 0
    private var goodFrames = 0
    private var sharpSince: TimeInterval?
    private var lastSpoken: [CaptureState: TimeInterval] = [:]

    init(
        config: CoachConfig = CoachConfig(),
        phrases: CoachPhrases = CoachPhrases(),
        clock: @escaping TimeSource = SystemClock.now
    ) {
        self.config = config
        self.phrases = phrases
        self.clock = clock
    }

    @discardableResult
    func start(at now: TimeInterval? = nil) -> CaptureUpdate {
        let timestamp = now ?? clock()
        goodFrames = 0
        sharpSince = nil
        lastSpoken.removeAll()
        lastFrameAt = timestamp
        return transition(to: .aiming, phrase: nil, at: timestamp)
    }

    @discardableResult
    func stop(at now: TimeInterval? = nil) -> CaptureUpdate {
        goodFrames = 0
        sharpSince = nil
        return transition(to: .idle, phrase: nil, at: now ?? clock())
    }

    @discardableResult
    func noteFrameArrived(at now: TimeInterval? = nil) -> CaptureUpdate? {
        let timestamp = now ?? clock()
        lastFrameAt = timestamp
        return recoverIfLost(at: timestamp)
    }

    @discardableResult
    func ingest(score: Double, motion: Double?, at now: TimeInterval? = nil) -> CaptureUpdate? {
        let timestamp = now ?? clock()
        lastFrameAt = timestamp
        if let recovered = recoverIfLost(at: timestamp) { return recovered }
        guard state == .aiming || state == .holdStill || state == .sharp else { return nil }

        let isGood = score >= config.blurThreshold && (motion ?? 0) <= config.motionThreshold
        goodFrames = isGood ? goodFrames + 1 : 0

        switch state {
        case .aiming, .holdStill:
            if isGood && goodFrames >= config.minGoodFrames {
                sharpSince = timestamp
                return transition(to: .sharp, phrase: phrases.sharp, at: timestamp)
            }
            if !isGood && state == .aiming {
                return transition(to: .holdStill, phrase: phrases.holdStill, at: timestamp)
            }
            return nil
        case .sharp:
            if !isGood {
                sharpSince = nil
                return transition(to: .holdStill, phrase: phrases.holdStill, at: timestamp)
            }
            if let since = sharpSince, timestamp - since >= config.saveAfter {
                return transition(to: .saved, phrase: phrases.saved, at: timestamp)
            }
            return nil
        default:
            return nil
        }
    }

    @discardableResult
    func tick(at now: TimeInterval? = nil) -> CaptureUpdate? {
        let timestamp = now ?? clock()
        guard state == .aiming || state == .holdStill || state == .sharp else { return nil }
        guard timestamp - lastFrameAt > config.cameraOffAfter else { return nil }
        goodFrames = 0
        sharpSince = nil
        return transition(to: .cameraLost, phrase: phrases.cameraLost, at: timestamp, debounce: false)
    }

    private func recoverIfLost(at timestamp: TimeInterval) -> CaptureUpdate? {
        guard state == .cameraLost else { return nil }
        goodFrames = 0
        sharpSince = nil
        return transition(to: .aiming, phrase: phrases.cameraBack, at: timestamp)
    }

    private func transition(
        to next: CaptureState,
        phrase: String?,
        at timestamp: TimeInterval,
        debounce: Bool = true
    ) -> CaptureUpdate {
        let previous = state
        var spoken: String?
        if let phrase {
            let recent = lastSpoken[next].map { timestamp - $0 < config.minPhraseInterval } ?? false
            if !debounce || !recent {
                spoken = phrase
                lastSpoken[next] = timestamp
            }
        }
        state = next
        let update = CaptureUpdate(previous: previous, state: next, phrase: spoken, timestamp: timestamp)
        onUpdate?(update)
        return update
    }
}
