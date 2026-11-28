import XCTest
@testable import CaptureAssist

final class SharpnessTests: XCTestCase {
    func testCheckerboardScoresFarAboveBlurThreshold() {
        let img = TestImages.checkerboard(width: 64, height: 64)
        let score = Sharpness.varianceOfLaplacian(pixels: img, width: 64, height: 64)
        XCTAssertGreaterThan(score, 65.0 * 100)
    }

    func testFlatImageScoresZero() {
        let img = TestImages.flat(width: 64, height: 64)
        XCTAssertEqual(Sharpness.varianceOfLaplacian(pixels: img, width: 64, height: 64), 0, accuracy: 1e-9)
    }

    func testRampStandsInForBlurAndStaysBelowThreshold() {
        let img = TestImages.ramp(width: 64, height: 64)
        XCTAssertLessThan(Sharpness.varianceOfLaplacian(pixels: img, width: 64, height: 64), 65.0)
    }

    func testRowPaddingDoesNotChangeScore() {
        let tight = TestImages.checkerboard(width: 16, height: 16)
        let padded = TestImages.checkerboard(width: 16, height: 16, bytesPerRow: 32, padding: 255)
        let a = Sharpness.varianceOfLaplacian(pixels: tight, width: 16, height: 16)
        let b = Sharpness.varianceOfLaplacian(pixels: padded, width: 16, height: 16, bytesPerRow: 32)
        XCTAssertEqual(a, b, accuracy: 1e-9)
    }

    func testStrideStillSeesLargeCells() {
        let img = TestImages.checkerboard(width: 64, height: 64, cell: 8)
        let score = Sharpness.varianceOfLaplacian(pixels: img, width: 64, height: 64, stride: 2)
        XCTAssertGreaterThan(score, 1000)
    }

    func testAutoStrideMatchesPythonRule() {
        XCTAssertEqual(Sharpness.autoStride(width: 1280, height: 720), 4)
        XCTAssertEqual(Sharpness.autoStride(width: 100, height: 100), 1)
    }

    func testInvalidInputReturnsZero() {
        let tiny = [UInt8](repeating: 1, count: 4)
        XCTAssertEqual(Sharpness.varianceOfLaplacian(pixels: tiny, width: 2, height: 2), 0)
        let short = [UInt8](repeating: 1, count: 10)
        XCTAssertEqual(Sharpness.varianceOfLaplacian(pixels: short, width: 8, height: 8), 0)
        let flat = TestImages.flat(width: 8, height: 8)
        XCTAssertEqual(Sharpness.varianceOfLaplacian(pixels: flat, width: 8, height: 8, stride: 0), 0)
    }
}
