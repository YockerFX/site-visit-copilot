// Ported from Matteomio16/AI-vision-duo core/processors.py
// (VideoGate: baseline rate, burst on motion or speech start, motion measured
// against the last frame that was passed, not the last frame that arrived).
//
// The Pipecat plumbing, LLM context notes and photo saving were not ported.

import Foundation

/// Small grayscale thumbnail used only for the motion check.
public struct LumaSample: Equatable {
    public let width: Int
    public let height: Int
    public let values: [UInt8]

    public init(width: Int, height: Int, values: [UInt8]) {
        self.width = width
        self.height = height
        self.values = values
    }

    /// Samples a regular grid from an 8-bit grayscale buffer so that the short
    /// side has about `targetShortSide` samples. Returns nil on invalid geometry.
    public init?(
        pixels: UnsafeBufferPointer<UInt8>,
        width: Int,
        height: Int,
        bytesPerRow: Int,
        targetShortSide: Int = 32
    ) {
        guard width > 0, height > 0, bytesPerRow >= width else { return nil }
        guard pixels.count >= (height - 1) * bytesPerRow + width else { return nil }
        let step = Sharpness.autoStride(width: width, height: height, targetShortSide: targetShortSide)
        let sw = (width + step - 1) / step
        let sh = (height + step - 1) / step
        var out = [UInt8]()
        out.reserveCapacity(sw * sh)
        for y in 0..<sh {
            for x in 0..<sw {
                out.append(pixels[(y * step) * bytesPerRow + x * step])
            }
        }
        self.width = sw
        self.height = sh
        self.values = out
    }

    /// Mean absolute per-sample difference (0...255). Nil if the shapes differ.
    public func meanAbsoluteDifference(to other: LumaSample) -> Double? {
        guard width == other.width, height == other.height, values.count == other.values.count,
              !values.isEmpty else { return nil }
        var total = 0
        for i in 0..<values.count {
            total += abs(Int(values[i]) - Int(other.values[i]))
        }
        return Double(total) / Double(values.count)
    }
}

public struct FrameGateConfig: Equatable {
    /// config.py: target_fps
    public var baselineFPS: Double
    /// config.py: burst_fps
    public var burstFPS: Double
    /// config.py: burst_duration_s
    public var burstDuration: TimeInterval
    /// config.py: motion_threshold (mean abs diff on 0...255)
    public var motionThreshold: Double

    public init(
        baselineFPS: Double = 0.75,
        burstFPS: Double = 1.5,
        burstDuration: TimeInterval = 8.0,
        motionThreshold: Double = 16.0
    ) {
        self.baselineFPS = baselineFPS
        self.burstFPS = burstFPS
        self.burstDuration = burstDuration
        self.motionThreshold = motionThreshold
    }
}

public struct FrameGateDecision: Equatable {
    /// True if this frame should be scored/evaluated now.
    public let evaluate: Bool
    /// Mean abs diff against the last evaluated frame, if both samples exist.
    public let motion: Double?
}

/// Decides per camera frame whether to evaluate it. Not thread-safe: call from
/// one queue (the video output queue).
public final class FrameGate {
    public let config: FrameGateConfig
    public private(set) var burstCount = 0
    public private(set) var lastMotion: Double?

    private var burstUntil: TimeInterval = 0
    private var lastPassedAt: TimeInterval?
    private var previousSample: LumaSample?

    public init(config: FrameGateConfig = FrameGateConfig()) {
        self.config = config
    }

    public func isBursting(at now: TimeInterval) -> Bool {
        return now < burstUntil
    }

    /// External trigger: the user started talking, the next frame matters.
    public func speechStarted(at now: TimeInterval) {
        startBurst(at: now)
    }

    public func reset() {
        burstUntil = 0
        lastPassedAt = nil
        previousSample = nil
        lastMotion = nil
    }

    /// Call for every frame that arrives. `sample` may be nil if you cannot
    /// produce one (then no motion burst is possible for that frame).
    public func decide(sample: LumaSample?, at now: TimeInterval) -> FrameGateDecision {
        var motion: Double?
        if let sample = sample, let previous = previousSample {
            motion = sample.meanAbsoluteDifference(to: previous)
            if let m = motion, m > config.motionThreshold {
                startBurst(at: now)
            }
        }
        lastMotion = motion

        let fps = isBursting(at: now) ? config.burstFPS : config.baselineFPS
        let interval = fps > 0 ? 1.0 / fps : .infinity
        if let last = lastPassedAt, now - last < interval {
            return FrameGateDecision(evaluate: false, motion: motion)
        }
        lastPassedAt = now
        previousSample = sample
        return FrameGateDecision(evaluate: true, motion: motion)
    }

    private func startBurst(at now: TimeInterval) {
        // A running burst is not extended, same as the Python source.
        if now < burstUntil { return }
        burstUntil = now + config.burstDuration
        burstCount += 1
    }
}
