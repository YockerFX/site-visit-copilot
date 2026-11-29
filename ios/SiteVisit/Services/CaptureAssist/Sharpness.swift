// Credit: algorithm adapted from core/processors.py in the Matteomio16/AI-vision-duo repository.
// Pure Swift + optional CoreVideo Y-plane adapter.

import Foundation

enum Sharpness {
    /// Stride that brings the short side to roughly `targetShortSide` samples.
    static func autoStride(width: Int, height: Int, targetShortSide: Int = 160) -> Int {
        guard targetShortSide > 0 else { return 1 }
        return max(1, min(width, height) / targetShortSide)
    }

    /// Variance of the 4-neighbor Laplacian of an 8-bit grayscale image.
    /// Higher means crisper edges; flat or blurred frames score low.
    static func varianceOfLaplacian(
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
            Double(pixels[(y * stride) * bytesPerRow + x * stride])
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

    /// Convenience overload for `[UInt8]`.
    static func varianceOfLaplacian(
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

enum PixelBufferLuma {
    static func isSupported(_ buffer: CVPixelBuffer) -> Bool {
        let format = CVPixelBufferGetPixelFormatType(buffer)
        return format == kCVPixelFormatType_420YpCbCr8BiPlanarFullRange
            || format == kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
    }

    static func withLuma<R>(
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

extension Sharpness {
    static func varianceOfLaplacian(pixelBuffer: CVPixelBuffer, stride: Int? = nil) -> Double? {
        PixelBufferLuma.withLuma(pixelBuffer) { pixels, width, height, bytesPerRow in
            let effectiveStride = stride ?? autoStride(width: width, height: height)
            return varianceOfLaplacian(
                pixels: pixels,
                width: width,
                height: height,
                bytesPerRow: bytesPerRow,
                stride: effectiveStride
            )
        }
    }
}
#endif
