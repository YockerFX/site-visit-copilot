// Ported from Matteomio16/AI-vision-duo core/processors.py
// (VideoGate._update_frame_buffer / best-frame use in capture_evidence_photo).
//
// Keeps exactly one payload (the best so far), so it does not hold several
// camera buffers hostage. If the payload is a CVPixelBuffer from
// AVCaptureVideoDataOutput, copy it to Data/UIImage first: retaining capture
// buffers starves the capture pool and makes the camera drop frames.

import Foundation

public typealias TimeSource = () -> TimeInterval

public enum SystemClock {
    public static let now: TimeSource = { ProcessInfo.processInfo.systemUptime }
}

public final class SharpFrameBuffer<Payload> {
    public struct Entry {
        public let payload: Payload
        public let score: Double
        public let timestamp: TimeInterval
    }

    public let window: TimeInterval
    private let clock: TimeSource
    private var entry: Entry?

    public init(window: TimeInterval = 3.0, clock: @escaping TimeSource = SystemClock.now) {
        self.window = window
        self.clock = clock
    }

    /// Offers a frame. It replaces the stored one if there is none, the stored
    /// one is older than the window, or its score is >= the stored score.
    public func add(_ payload: Payload, score: Double, at now: TimeInterval? = nil) {
        let t = now ?? clock()
        if let current = entry, (t - current.timestamp) <= window, score < current.score {
            return
        }
        entry = Entry(payload: payload, score: score, timestamp: t)
    }

    /// Best frame still inside the window, or nil.
    public func best(at now: TimeInterval? = nil) -> Entry? {
        let t = now ?? clock()
        guard let current = entry, (t - current.timestamp) <= window else { return nil }
        return current
    }

    public func reset() {
        entry = nil
    }
}
