import Foundation

typealias TimeSource = () -> TimeInterval

enum SystemClock {
    static let now: TimeSource = { ProcessInfo.processInfo.systemUptime }
}

final class SharpFrameBuffer<Payload> {
    struct Entry {
        let payload: Payload
        let score: Double
        let timestamp: TimeInterval
    }

    let window: TimeInterval
    private let clock: TimeSource
    private var entry: Entry?

    init(window: TimeInterval = 3.0, clock: @escaping TimeSource = SystemClock.now) {
        self.window = window
        self.clock = clock
    }

    func add(_ payload: Payload, score: Double, at now: TimeInterval? = nil) {
        let timestamp = now ?? clock()
        if let current = entry, (timestamp - current.timestamp) <= window, score < current.score {
            return
        }
        entry = Entry(payload: payload, score: score, timestamp: timestamp)
    }

    func best(at now: TimeInterval? = nil) -> Entry? {
        let timestamp = now ?? clock()
        guard let current = entry, (timestamp - current.timestamp) <= window else { return nil }
        return current
    }

    func reset() {
        entry = nil
    }
}
