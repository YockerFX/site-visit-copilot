// Ported from Matteomio16/AI-vision-duo core/processors.py
// (compute_sharpness: variance of the 2D discrete Laplacian, strided downscale).
//
// Pure Swift, Foundation only. The CVPixelBuffer adapter at the bottom is compiled
// only where CoreVideo exists (iOS/macOS), so the core stays testable anywhere.

import Foundation

public enum Sharpness {
    /// Stride that brings the short side to roughly `targetShortSide` samples.
    /// Same rule as the Python source: `max(1, min(w, h) // 160)`.
    public static func autoStride(width: Int, height: Int, targetShortSide: Int = 160) -> Int {
        guard targetShortSide > 0 else { return 1 }
        return max(1, min(width, height) / targetShortSide)
    }

    /// Variance of the 4-neighbour Laplacian of an 8-bit grayscale image.
    ///
    /// Higher means crisper edges; flat or blurred frames score low. Returns 0 for
    /// invalid input (too small, buffer shorter than the geometry requires).
    ///
    /// - Parameters:
    ///   - stride: sample every `stride`-th pixel in x and y before filtering. A
    ///     stride that matches a periodic pattern's period can alias it away
    ///     (a 1-px checkerboard sampled with stride 2 looks flat); real scenes do
    ///     not have that problem.
    public static func varianceOfLaplacian(
        pixels: UnsafeBufferPointer<UInt8>,
        width: Int,
        height: Int,
        bytesPerRow: Int,
        stride: Int = 1
    ) -> Double {
        guard stride >= 1, width >= 3, height >= 3, bytesPerRow >= width else { return 0 }
        guard pixels.count >= (height - 1) * bytesPerRow + width else { return 0 }

        let sw = (width + stride - 1) / stride
        let sh = (height + stride - 1) / stride
        guard sw >= 3, sh >= 3 else { return 0 }

        func px(_ x: Int, _ y: Int) -> Double {
            return Double(pixels[(y * stride) * bytesPerRow + x * stride])
        }

        var sum = 0.0
        var sumSq = 0.0
        var count = 0.0
        for y in 1..<(sh - 1) {
            for x in 1..<(sw - 1) {
                let lap = px(x - 1, y) + px(x + 1, y) + px(x, y - 1) + px(x, y + 1) - 4.0 * px(x, y)
                sum += lap
                sumSq += lap * lap
                count += 1
            }
        }
        guard count > 0 else { return 0 }
        let mean = sum / count
        return max(0, sumSq / count - mean * mean)
    }

    /// Convenience overload for a `[UInt8]` buffer.
    public static func varianceOfLaplacian(
        pixels: [UInt8],
        width: Int,
        height: Int,
        bytesPerRow: Int? = nil,
        stride: Int = 1
    ) -> Double {
        let bpr = bytesPerRow ?? width
        return pixels.withUnsafeBufferPointer { buf in
            varianceOfLaplacian(pixels: buf, width: width, height: height, bytesPerRow: bpr, stride: stride)
        }
    }
}

#if canImport(CoreVideo)
import CoreVideo

/// Access to the luma (Y) plane of a bi-planar 4:2:0 buffer ('420f' / '420v').
public enum PixelBufferLuma {
    public static func isSupported(_ buffer: CVPixelBuffer) -> Bool {
        let format = CVPixelBufferGetPixelFormatType(buffer)
        return format == kCVPixelFormatType_420YpCbCr8BiPlanarFullRange
            || format == kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
    }

    /// Locks the buffer, hands the Y plane to `body` as (pixels, width, height,
    /// bytesPerRow), unlocks. Returns nil for unsupported formats. The pointer
    /// must not escape `body`.
    public static func withLuma<R>(
        _ buffer: CVPixelBuffer,
        _ body: (UnsafeBufferPointer<UInt8>, Int, Int, Int) -> R
    ) -> R? {
        guard isSupported(buffer) else { return nil }
        CVPixelBufferLockBaseAddress(buffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddressOfPlane(buffer, 0) else { return nil }
        let width = CVPixelBufferGetWidthOfPlane(buffer, 0)
        let height = CVPixelBufferGetHeightOfPlane(buffer, 0)
        let bytesPerRow = CVPixelBufferGetBytesPerRowOfPlane(buffer, 0)
        let typed = base.assumingMemoryBound(to: UInt8.self)
        let view = UnsafeBufferPointer(start: typed, count: bytesPerRow * height)
        return body(view, width, height, bytesPerRow)
    }
}

public extension Sharpness {
    /// Variance of Laplacian on the Y plane. `stride` nil means `autoStride`.
    /// Returns nil if the pixel format is not 420f/420v.
    static func varianceOfLaplacian(pixelBuffer: CVPixelBuffer, stride: Int? = nil) -> Double? {
        return PixelBufferLuma.withLuma(pixelBuffer) { pixels, width, height, bytesPerRow in
            let s = stride ?? autoStride(width: width, height: height)
            return varianceOfLaplacian(
                pixels: pixels, width: width, height: height, bytesPerRow: bytesPerRow, stride: s)
        }
    }
}

public extension LumaSample {
    /// Downscaled luma sample from the Y plane of a 420f/420v buffer.
    init?(pixelBuffer: CVPixelBuffer, targetShortSide: Int = 32) {
        let result: LumaSample?? = PixelBufferLuma.withLuma(pixelBuffer) { pixels, width, height, bytesPerRow in
            LumaSample(
                pixels: pixels, width: width, height: height,
                bytesPerRow: bytesPerRow, targetShortSide: targetShortSide)
        }
        guard let flat = result, let sample = flat else { return nil }
        self = sample
    }
}
#endif
