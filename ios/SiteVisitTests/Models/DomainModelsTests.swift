import XCTest
@testable import SiteVisit

final class DomainModelsTests: XCTestCase {
    func testObjectBriefHasCollectedDataFalseWhenOnlyJobInfoPresent() {
        let brief = ObjectBrief(
            visitId: "v-1",
            objectSummary: nil,
            jobDescription: "Install heat pump",
            jobTypes: [.heatPump],
            buildingType: nil,
            constructionYear: nil,
            eraLabel: nil,
            collectedNotes: [],
            priorRiskHints: [],
            pinnedPhotos: [],
            isFirstTechnicalVisit: true
        )
        XCTAssertFalse(brief.hasCollectedData)
    }

    func testObjectBriefHasCollectedDataTrueWhenAnyPriorFactExists() {
        let withYear = ObjectBrief(
            visitId: "v-2",
            objectSummary: nil,
            jobDescription: "Install PV",
            jobTypes: [.pv],
            buildingType: nil,
            constructionYear: 1978,
            eraLabel: nil,
            collectedNotes: [],
            priorRiskHints: [],
            pinnedPhotos: [],
            isFirstTechnicalVisit: false
        )
        XCTAssertTrue(withYear.hasCollectedData)

        let withNote = ObjectBrief(
            visitId: "v-3",
            objectSummary: nil,
            jobDescription: "Install PV",
            jobTypes: [.pv],
            buildingType: nil,
            constructionYear: nil,
            eraLabel: nil,
            collectedNotes: ["Old fuse panel in cellar"],
            priorRiskHints: [],
            pinnedPhotos: [],
            isFirstTechnicalVisit: false
        )
        XCTAssertTrue(withNote.hasCollectedData)
    }

    func testAuditChecklistRequiredProgressAcrossZones() {
        let slot1 = ChecklistSlot(
            id: "s1", zoneId: "z1", title: "Roof", prompt: "Roof", hint: nil,
            kind: .photo, required: true, targetCategory: .roofOverview,
            factKeys: [], choices: [], unit: nil, status: .captured,
            capturedPhotoIds: ["p1"], textAnswer: nil, selectedChoice: nil,
            numericAnswer: nil, skipReason: nil
        )
        let slot2 = ChecklistSlot(
            id: "s2", zoneId: "z1", title: "Note", prompt: "Note", hint: nil,
            kind: .freetext, required: false, targetCategory: nil,
            factKeys: [], choices: [], unit: nil, status: .captured,
            capturedPhotoIds: [], textAnswer: "ok", selectedChoice: nil,
            numericAnswer: nil, skipReason: nil
        )
        let slot3 = ChecklistSlot(
            id: "s3", zoneId: "z2", title: "Meter", prompt: "Meter", hint: nil,
            kind: .photo, required: true, targetCategory: .meterCabinet,
            factKeys: [], choices: [], unit: nil, status: .pending,
            capturedPhotoIds: [], textAnswer: nil, selectedChoice: nil,
            numericAnswer: nil, skipReason: nil
        )
        let slot4 = ChecklistSlot(
            id: "s4", zoneId: "z2", title: "HAK", prompt: "HAK", hint: nil,
            kind: .photo, required: true, targetCategory: .houseConnectionBox,
            factKeys: [], choices: [], unit: nil, status: .verified,
            capturedPhotoIds: ["p2"], textAnswer: nil, selectedChoice: nil,
            numericAnswer: nil, skipReason: nil
        )

        let checklist = AuditChecklist(
            id: "cl-1",
            visitId: "v-1",
            jobTypes: [.pv],
            templateName: "PV Visit",
            fetchedAt: Date(),
            zones: [
                ChecklistZone(id: "z1", title: "Roof", order: 1, slots: [slot1, slot2]),
                ChecklistZone(id: "z2", title: "Electrical", order: 2, slots: [slot3, slot4]),
            ]
        )

        XCTAssertEqual(checklist.totalRequiredCount, 3)
        XCTAssertEqual(checklist.completedRequiredCount, 2)
        XCTAssertEqual(checklist.requiredPhotoSlots.count, 3)
    }

    func testVerificationResultBucketFilteringAndResolution() {
        var result = VerificationResult(
            visitId: "v-1",
            checkedAt: Date(),
            outcome: .actionRequired,
            summaryMessage: "4 open",
            issues: [
                VerificationIssue(id: "i1", kind: .retakePhoto, severity: .warning, title: "Blurry", instruction: "Retake", reasonDetail: nil, slotId: "s1", zoneId: nil, itemId: nil, photoId: nil, blocking: true, isResolved: false),
                VerificationIssue(id: "i2", kind: .missingItem, severity: .warning, title: "Missing HAK", instruction: "Capture", reasonDetail: nil, slotId: "s2", zoneId: nil, itemId: nil, photoId: nil, blocking: true, isResolved: false),
                VerificationIssue(id: "i3", kind: .riskFlag, severity: .critical, title: "Asbestos", instruction: "Close-up", reasonDetail: nil, slotId: nil, zoneId: nil, itemId: nil, photoId: nil, blocking: true, isResolved: false),
                VerificationIssue(id: "i4", kind: .conflict, severity: .info, title: "Tank conflict", instruction: "Confirm", reasonDetail: nil, slotId: nil, zoneId: nil, itemId: nil, photoId: nil, blocking: false, isResolved: false),
            ]
        )

        XCTAssertEqual(result.retakeIssues.count, 1)
        XCTAssertEqual(result.missingIssues.count, 1)
        XCTAssertEqual(result.riskAndConflictIssues.count, 2)
        XCTAssertTrue(result.hasBlockingIssues)

        result.issues[0].isResolved = true
        result.issues[1].isResolved = true
        result.issues[2].isResolved = true

        XCTAssertEqual(result.retakeIssues.count, 0)
        XCTAssertEqual(result.missingIssues.count, 0)
        XCTAssertEqual(result.riskAndConflictIssues.count, 1)
        XCTAssertFalse(result.hasBlockingIssues)
    }
}
