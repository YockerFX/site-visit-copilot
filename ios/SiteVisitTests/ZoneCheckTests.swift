import XCTest
@testable import SiteVisit

final class ZoneCheckTests: XCTestCase {
    private func slot(_ id: String, required: Bool, kind: SlotKind = .photo, status: SlotStatus = .pending) -> ChecklistSlot {
        ChecklistSlot(
            id: id,
            zoneId: "basement",
            title: "Title \(id)",
            prompt: "Prompt",
            hint: nil,
            kind: kind,
            required: required,
            targetCategory: nil,
            factKeys: [],
            choices: [],
            unit: nil,
            status: status,
            capturedPhotoIds: []
        )
    }

    private func zone(_ slots: [ChecklistSlot]) -> ChecklistZone {
        ChecklistZone(id: "basement", title: "Basement", order: 0, slots: slots)
    }

    func testReturnsMissingRequiredSlotsInOrder() {
        let zone = zone([
            slot("meter", required: true),
            slot("fuse", required: true),
            slot("hak", required: true)
        ])

        XCTAssertEqual(ZoneCheck.zoneCheck(zone: zone, captured: ["fuse"]), ["Title meter", "Title hak"])
    }

    func testCompleteZoneReturnsEmpty() {
        let zone = zone([slot("meter", required: true), slot("fuse", required: true)])

        XCTAssertEqual(ZoneCheck.zoneCheck(zone: zone, captured: ["meter", "fuse"]), [])
    }

    func testOptionalSlotsAreIgnored() {
        let zone = zone([
            slot("meter", required: true),
            slot("cable", required: false, kind: .number)
        ])

        XCTAssertEqual(ZoneCheck.zoneCheck(zone: zone, captured: ["meter"]), [])
    }

    func testCompletedSlotIdsCountsSkippedButNotRetake() {
        let checklist = AuditChecklist(
            id: "c",
            visitId: "v",
            jobTypes: [.pv],
            templateName: "PV",
            fetchedAt: Date(),
            zones: [zone([
                slot("a", required: true, status: .captured),
                slot("b", required: true, status: .verified),
                slot("c", required: true, status: .skipped),
                slot("d", required: true, status: .retakeNeeded),
                slot("e", required: true, status: .pending)
            ])]
        )

        XCTAssertEqual(ZoneCheck.completedSlotIds(in: checklist), ["a", "b", "c"])
    }

    func testGuidedOrderSkipsDoneSlotsAndEndsWithNil() {
        let slots = [
            slot("a", required: true),
            slot("b", required: true, status: .captured),
            slot("c", required: true, status: .retakeNeeded)
        ]

        XCTAssertEqual(GuidedCaptureOrder.nextSlotId(after: nil, in: slots), "a")
        XCTAssertEqual(GuidedCaptureOrder.nextSlotId(after: "a", in: slots), "c")
        XCTAssertNil(GuidedCaptureOrder.nextSlotId(after: "c", in: slots))
    }

    func testGuidedOrderListsPhotoSlotsByZoneOrder() {
        let checklist = AuditChecklist(
            id: "c",
            visitId: "v",
            jobTypes: [.pv],
            templateName: "PV",
            fetchedAt: Date(),
            zones: [
                ChecklistZone(id: "z2", title: "Second", order: 1, slots: [slot("late", required: true)]),
                ChecklistZone(id: "z1", title: "First", order: 0, slots: [
                    slot("early", required: true),
                    slot("note", required: false, kind: .freetext)
                ])
            ]
        )

        XCTAssertEqual(GuidedCaptureOrder.photoSlots(in: checklist).map(\.id), ["early", "late"])
    }
}
