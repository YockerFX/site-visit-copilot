import CoreGraphics
import Foundation
import UIKit

enum CoachingHint: String, CaseIterable, Equatable, Sendable {
    case stepCloser = "Step closer"
    case moreLight = "More light, tap the torch"
    case holdStill = "Hold still"
    case wholeCabinet = "Whole cabinet in frame"

    var phrase: String { rawValue }
}

enum PostShotIssue: String, Equatable, Sendable {
    case dark
    case blurry
    case overexposed
}

struct PostShotDecision: Equatable, Sendable {
    let passed: Bool
    let issue: PostShotIssue?
    let message: String?
    let coachingHint: CoachingHint?
    let attempt: Int
    let sharpness: Double
    let meanLuma: Double

    var canKeepAnyway: Bool {
        !passed && attempt >= 2
    }

    var primaryActionTitle: String {
        passed ? "Continue" : "Retake"
    }
}

enum PostShotQualityEvaluator {
    static let minSharpness: Double = 65.0
    static let minMeanLuma: Double = 55.0
    static let maxMeanLuma: Double = 235.0

    static func decide(
        sharpness: Double,
        meanLuma: Double,
        attempt: Int
    ) -> PostShotDecision {
        let safeAttempt = max(1, attempt)
        if meanLuma < minMeanLuma {
            return PostShotDecision(
                passed: false,
                issue: .dark,
                message: "Photo is a bit dark. Try once more with the torch.",
                coachingHint: .moreLight,
                attempt: safeAttempt,
                sharpness: sharpness,
                meanLuma: meanLuma
            )
        }
        if meanLuma > maxMeanLuma {
            return PostShotDecision(
                passed: false,
                issue: .overexposed,
                message: "Photo is too bright. Step away from the glare and try once more.",
                coachingHint: .stepCloser,
                attempt: safeAttempt,
                sharpness: sharpness,
                meanLuma: meanLuma
            )
        }
        if sharpness < minSharpness {
            return PostShotDecision(
                passed: false,
                issue: .blurry,
                message: "Photo is a bit blurry. Hold still and try once more.",
                coachingHint: .holdStill,
                attempt: safeAttempt,
                sharpness: sharpness,
                meanLuma: meanLuma
            )
        }
        return PostShotDecision(
            passed: true,
            issue: nil,
            message: nil,
            coachingHint: nil,
            attempt: safeAttempt,
            sharpness: sharpness,
            meanLuma: meanLuma
        )
    }

    static func evaluate(jpegData: Data, attempt: Int) -> PostShotDecision {
        guard let metrics = measureGrayscaleMetrics(jpegData: jpegData) else {
            return decide(sharpness: 0, meanLuma: 128, attempt: attempt)
        }
        return decide(
            sharpness: metrics.sharpness,
            meanLuma: metrics.meanLuma,
            attempt: attempt
        )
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
