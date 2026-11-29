import Foundation
import OSLog

enum DebugLog {
    private static let logger = Logger(subsystem: "com.reonic.sitevisit", category: "AutoCapture")
    private static let queue = DispatchQueue(label: "com.reonic.sitevisit.debuglog")
    private static let formatter: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withTime, .withFractionalSeconds]
        return f
    }()

    static var logFileURL: URL {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        return docs.appendingPathComponent("autocapture_debug.log")
    }

    static func log(_ tag: String, _ message: String) {
        let ts = formatter.string(from: Date())
        let line = "[\(ts)] [\(tag)] \(message)"
        logger.notice("\(line, privacy: .public)")

        // Console echo and the Documents log file are debug-build aids only.
        #if DEBUG
        print(line)
        fflush(stdout)

        queue.async {
            let url = logFileURL
            let data = Data((line + "\n").utf8)
            if FileManager.default.fileExists(atPath: url.path) {
                if let attrs = try? FileManager.default.attributesOfItem(atPath: url.path),
                   let size = attrs[.size] as? NSNumber,
                   size.int64Value > 2_000_000 {
                    try? FileManager.default.removeItem(at: url)
                }
            }
            if let handle = try? FileHandle(forWritingTo: url) {
                defer { try? handle.close() }
                _ = try? handle.seekToEnd()
                try? handle.write(contentsOf: data)
            } else {
                try? data.write(to: url, options: .atomic)
            }
        }
        #endif
    }

    static func clear() {
        queue.async {
            try? FileManager.default.removeItem(at: logFileURL)
        }
    }
}
