#if DEBUG
import SwiftUI
import UIKit

/// Debug-only: the photo review screen with a generated placeholder picture, for scripted screenshots
/// (`./ios/cli run --env SITEVISIT_DEBUG_SCREEN=photoreview`).
struct DebugPhotoReviewDemo: View {
    var body: some View {
        GuidedCameraReviewView(
            review: Self.sampleReview(),
            stepTitle: "Meter cabinet (open)",
            onUse: {},
            onKeepAnyway: {},
            onRetake: {}
        )
    }

    static func sampleReview() -> CameraReview {
        let size = CGSize(width: 1200, height: 900)
        let image = UIGraphicsImageRenderer(size: size).image { context in
            UIColor(white: 0.84, alpha: 1).setFill()
            context.fill(CGRect(origin: .zero, size: size))
            UIColor(white: 0.58, alpha: 1).setFill()
            context.fill(CGRect(x: 220, y: 120, width: 760, height: 660))
            UIColor(white: 0.92, alpha: 1).setFill()
            for column in 0..<3 {
                let rect = CGRect(x: 280 + column * 230, y: 200, width: 190, height: 190)
                context.cgContext.fillEllipse(in: rect)
            }
            UIColor(white: 0.40, alpha: 1).setFill()
            context.fill(CGRect(x: 280, y: 480, width: 640, height: 40))
            context.fill(CGRect(x: 280, y: 560, width: 640, height: 40))
        }
        let data = image.jpegData(compressionQuality: 0.8) ?? Data()
        return CameraReview(
            jpegData: data,
            slotId: "meter_cabinet_open",
            origin: .auto,
            category: .meterCabinet,
            subjectLabel: nil,
            sharpness: 140,
            facts: [
                OnDeviceDraftFact(key: "meter_cabinet.meter_type", value: "Ferraris", confidence: 0.8),
                OnDeviceDraftFact(key: "meter_cabinet.fuse_type", value: "Screw-in fuses", confidence: 0.7)
            ],
            decision: PostShotQualityEvaluator.decide(sharpness: 140, meanLuma: 128, attempt: 1)
        )
    }
}
#endif
