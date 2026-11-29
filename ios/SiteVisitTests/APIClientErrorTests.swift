import XCTest
@testable import SiteVisit

final class APIClientErrorTests: XCTestCase {
    func testAuthAndMissingVisitAreNotReportedAsGenericServerErrors() {
        XCTAssertTrue(APIClientError.httpStatus(401, "").localizedDescription.contains("API token"))
        XCTAssertTrue(APIClientError.httpStatus(404, "").localizedDescription.contains("visit"))
        XCTAssertTrue(APIClientError.httpStatus(500, "boom").localizedDescription.contains("500"))
    }
}
