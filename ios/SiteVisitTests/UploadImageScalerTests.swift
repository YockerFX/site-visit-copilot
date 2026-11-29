import UIKit
import XCTest
@testable import SiteVisit

final class UploadImageScalerTests: XCTestCase {
    private func jpeg(width: CGFloat, height: CGFloat) -> Data {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        return UIGraphicsImageRenderer(size: CGSize(width: width, height: height), format: format)
            .image { ctx in UIColor.gray.setFill(); ctx.fill(CGRect(x: 0, y: 0, width: width, height: height)) }
            .jpegData(compressionQuality: 1)!
    }

    func testLargePhotoIsScaledToMaxEdge() {
        let out = UploadImageScaler.jpeg(jpeg(width: 4032, height: 3024))
        let image = UIImage(data: out)!
        XCTAssertEqual(max(image.size.width, image.size.height), 2400)
    }

    func testSmallPhotoIsUntouched() {
        let input = jpeg(width: 800, height: 600)
        XCTAssertEqual(UploadImageScaler.jpeg(input), input)
    }
}
