import Foundation

struct LumaSample: Equatable, Sendable {
    let width: Int
    let height: Int
    let values: [UInt8]

    init(width: Int, height: Int, values: [UInt8]) {
        self.width = width
        self.height = height
        self.values = values
    }

    init?(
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

    func meanAbsoluteDifference(to other: LumaSample) -> Double? {
        guard width == other.width, height == other.height, values.count == other.values.count,
              !values.isEmpty else { return nil }
        var total = 0
        for index in 0..<values.count {
            total += abs(Int(values[index]) - Int(other.values[index]))
        }
        return Double(total) / Double(values.count)
    }
}

#if canImport(CoreVideo)
import CoreVideo

extension LumaSample {
    static func from(pixelBuffer: CVPixelBuffer, targetShortSide: Int = 32) -> LumaSample? {
        PixelBufferLuma.withLuma(pixelBuffer) { pixels, width, height, bytesPerRow in
            LumaSample(
                pixels: pixels,
                width: width,
                height: height,
                bytesPerRow: bytesPerRow,
                targetShortSide: targetShortSide
            )
        } ?? nil
    }
}
#endif

struct FrameGateConfig: Equatable, Sendable {
    var baselineFPS: Double
    var burstFPS: Double
    var burstDuration: TimeInterval
    var motionThreshold: Double

    init(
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

struct FrameGateDecision: Equatable, Sendable {
    let evaluate: Bool
    let motion: Double?
}

/// Decides per camera frame whether to evaluate it.
/// Call strictly from one serial video output queue.
final class FrameGate {
    let config: FrameGateConfig
    private(set) var burstCount = 0
    private(set) var lastMotion: Double?

    private var burstUntil: TimeInterval = 0
    private var lastPassedAt: TimeInterval?
    private var previousSample: LumaSample?

    init(config: FrameGateConfig = FrameGateConfig()) {
        self.config = config
    }

    func isBursting(at now: TimeInterval) -> Bool {
        now < burstUntil
    }

    func speechStarted(at now: TimeInterval) {
        startBurst(at: now)
    }

    func reset() {
        burstUntil = 0
        lastPassedAt = nil
        previousSample = nil
        lastMotion = nil
    }

    func decide(sample: LumaSample?, at now: TimeInterval) -> FrameGateDecision {
        var motion: Double?
        if let sample, let previous = previousSample {
            motion = sample.meanAbsoluteDifference(to: previous)
            if let motion, motion > config.motionThreshold {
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
        // Do not extend a running burst.
        if now < burstUntil { return }
        burstUntil = now + config.burstDuration
        burstCount += 1
    }
}
