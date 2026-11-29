import XCTest
@testable import SiteVisit

final class CategoryBadgeTests: XCTestCase {
    func testEquipmentCategoriesMapToBadgeGroups() {
        XCTAssertEqual(ReonicCategory(equipment: .meterCabinet), .electrical)
        XCTAssertEqual(ReonicCategory(equipment: .houseConnectionBox), .electrical)
        XCTAssertEqual(ReonicCategory(equipment: .heatPump), .heating)
        XCTAssertEqual(ReonicCategory(equipment: .heaterNameplate), .heating)
        XCTAssertEqual(ReonicCategory(equipment: .roofOverview), .solar)
        XCTAssertEqual(ReonicCategory(equipment: .other), .general)
        for equipment in EquipmentCategory.allCases {
            XCTAssertFalse(ReonicCategory(equipment: equipment).label.isEmpty)
        }
    }

    func testJobTypesMapToBadgeGroups() {
        XCTAssertEqual(ReonicCategory(jobType: .pv), .solar)
        XCTAssertEqual(ReonicCategory(jobType: .heatPump), .heating)
        XCTAssertEqual(ReonicCategory(jobType: .battery), .storage)
        XCTAssertEqual(ReonicCategory(jobType: .wallbox), .electrical)
    }

    func testWatchOutTextIsInferredAndUnknownTextGetsNoBadge() {
        XCTAssertEqual(ReonicCategory.infer(from: "Check corrugated garage roof for asbestos"), .safety)
        XCTAssertEqual(ReonicCategory.infer(from: "Meter cabinet likely needs full upgrade"), .electrical)
        XCTAssertEqual(ReonicCategory.infer(from: "Old boiler in the basement"), .heating)
        XCTAssertNil(ReonicCategory.infer(from: "Ask about parking"))
    }

    func testEveryCategoryTextHasAtLeast4_5ToOneContrastOnTheTintedBackground() {
        let surfaces: [UInt] = [0xFFFFFF, 0xF4F4F5, 0xFDFDFB]
        for category in ReonicCategory.allCases {
            for surface in surfaces {
                let background = ReonicContrast.blend(
                    hue: category.hex.hue,
                    opacity: ReonicTheme.CategoryTint.backgroundOpacity,
                    over: surface
                )
                let ratio = ReonicContrast.ratio(category.hex.text, background)
                XCTAssertGreaterThanOrEqual(ratio, 4.5, "\(category) on \(String(surface, radix: 16)): \(ratio)")
            }
        }
    }

    func testContrastHelperKnownValues() {
        XCTAssertEqual(ReonicContrast.ratio(0x000000, 0xFFFFFF), 21.0, accuracy: 0.01)
        XCTAssertEqual(ReonicContrast.ratio(0xFFFFFF, 0xFFFFFF), 1.0, accuracy: 0.001)
        XCTAssertEqual(ReonicContrast.blend(hue: 0x000000, opacity: 0.5, over: 0xFFFFFF), 0x808080)
    }

    func testBadgeRowShowsAtMostThreeThenPlusN() {
        let items = JobType.allCases.map { ReonicBadgeItem(jobType: $0) }
        let split = ReonicBadgeItem.split(items, maxVisible: 3)
        XCTAssertEqual(split.visible.count, 3)
        XCTAssertEqual(split.hiddenCount, 1)

        let few = ReonicBadgeItem.split(Array(items.prefix(2)), maxVisible: 3)
        XCTAssertEqual(few.visible.count, 2)
        XCTAssertEqual(few.hiddenCount, 0)
    }

    func testSafetyBadgeKeepsItsOwnIconApartFromCriticalSeverity() {
        XCTAssertNotEqual(ReonicCategory.safety.systemImage, FlagSeverity.critical.systemImage)
        XCTAssertNotEqual(ReonicCategory.safety.hex.text, 0xC93B28)
    }
}
