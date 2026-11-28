import Foundation

/// Synthetic 8-bit grayscale buffers. `bytesPerRow` larger than `width` fills the
/// row padding with `padding` to catch code that reads past the row.
enum TestImages {
    static func checkerboard(
        width: Int, height: Int, cell: Int = 1, bytesPerRow: Int? = nil, padding: UInt8 = 77
    ) -> [UInt8] {
        let bpr = bytesPerRow ?? width
        var out = [UInt8](repeating: padding, count: bpr * height)
        for y in 0..<height {
            for x in 0..<width {
                out[y * bpr + x] = ((x / cell) + (y / cell)) % 2 == 0 ? 0 : 255
            }
        }
        return out
    }

    static func flat(width: Int, height: Int, value: UInt8 = 128) -> [UInt8] {
        return [UInt8](repeating: value, count: width * height)
    }

    /// Horizontal ramp: stands in for a heavily blurred frame (Laplacian ~ 0).
    static func ramp(width: Int, height: Int) -> [UInt8] {
        var out = [UInt8](repeating: 0, count: width * height)
        for y in 0..<height {
            for x in 0..<width {
                out[y * width + x] = UInt8((x * 255) / (width - 1))
            }
        }
        return out
    }
}

final class FakeClock {
    var now: TimeInterval = 0
    var clock: () -> TimeInterval { return { [unowned self] in self.now } }
}
