import CoreGraphics
import Foundation
import UIKit

enum PostShotIssue: String, Equatable, Sendable {
    case dark
    case blurry
    case overexposed
}

/// Plain verdict on a just-taken photo. `message` is already in words for the consultant.
struct PostShotDecision: Equatable, Sendable {
    let passed: Bool
    let issue: PostShotIssue?
    let message: String?
    let attempt: Int
    let sharpness: Double
    let meanLuma: Double

    /// After a second failed try the consultant may keep the photo anyway.
    var canKeepAnyway: Bool {
        !passed && attempt >= 2
    }
}

enum PostShotQualityEvaluator {
    static let minSharpness: Double = 65.0
    static let minMeanLuma: Double = 55.0
    static let maxMeanLuma: Double = 235.0

    static func decide(sharpness: Double, meanLuma: Double, attempt: Int) -> PostShotDecision {
        let safeAttempt = max(1, attempt)
        if meanLuma < minMeanLuma {
            return PostShotDecision(
                passed: false, issue: .dark,
                message: "Photo is too dark. Turn on the flashlight and retake it.",
                attempt: safeAttempt, sharpness: sharpness, meanLuma: meanLuma
            )
        }
        if meanLuma > maxMeanLuma {
            return PostShotDecision(
                passed: false, issue: .overexposed,
                message: "Photo is too bright. Move away from the glare and retake it.",
                attempt: safeAttempt, sharpness: sharpness, meanLuma: meanLuma
            )
        }
        if sharpness < minSharpness {
            return PostShotDecision(
                passed: false, issue: .blurry,
                message: "Photo is blurry. Hold still and retake it.",
                attempt: safeAttempt, sharpness: sharpness, meanLuma: meanLuma
            )
        }
        return PostShotDecision(
            passed: true, issue: nil, message: nil,
            attempt: safeAttempt, sharpness: sharpness, meanLuma: meanLuma
        )
    }

    /// Unreadable image data is not judged (treated as neutral), so a decoding hiccup never blocks the consultant.
    static func evaluate(jpegData: Data, attempt: Int) -> PostShotDecision {
        guard let metrics = measureGrayscaleMetrics(jpegData: jpegData) else {
            return decide(sharpness: 120, meanLuma: 128, attempt: attempt)
        }
        return decide(sharpness: metrics.sharpness, meanLuma: metrics.meanLuma, attempt: attempt)
    }

    static func measureGrayscaleMetrics(jpegData: Data) -> (sharpness: Double, meanLuma: Double)? {
        guard let image = UIImage(data: jpegData), let cgImage = image.cgImage else {
            return nil
        }

        let maxDim = 240
        let srcW = cgImage.width
        let srcH = cgImage.height
        guard srcW >= 3, srcH >= 3 else { return nil }

        let scale = min(1.0, Double(maxDim) / Double(max(srcW, srcH)))
        let width = max(3, Int((Double(srcW) * scale).rounded()))
        let height = max(3, Int((Double(srcH) * scale).rounded()))

        var pixels = [UInt8](repeating: 0, count: width * height)
        let colorSpace = CGColorSpaceCreateDeviceGray()
        let created = pixels.withUnsafeMutableBytes { rawBuffer -> Bool in
            guard let baseAddress = rawBuffer.baseAddress,
                  let context = CGContext(
                    data: baseAddress,
                    width: width,
                    height: height,
                    bitsPerComponent: 8,
                    bytesPerRow: width,
                    space: colorSpace,
                    bitmapInfo: CGImageAlphaInfo.none.rawValue
                  ) else {
                return false
            }
            context.interpolationQuality = .medium
            context.draw(cgImage, in: CGRect(x: 0, y: 0, width: width, height: height))
            return true
        }
        guard created else { return nil }

        var sum = 0
        for value in pixels {
            sum += Int(value)
        }
        let meanLuma = Double(sum) / Double(pixels.count)
        let stride = Sharpness.autoStride(width: width, height: height, targetShortSide: 160)
        let sharpness = Sharpness.varianceOfLaplacian(
            pixels: pixels,
            width: width,
            height: height,
            bytesPerRow: width,
            stride: stride
        )
        return (sharpness: sharpness, meanLuma: meanLuma)
    }
}
