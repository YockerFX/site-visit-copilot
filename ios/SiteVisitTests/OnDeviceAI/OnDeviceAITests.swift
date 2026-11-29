import XCTest
@testable import SiteVisit

final class OnDeviceAITests: XCTestCase {
    func testEquipmentTextClassifierDeterministicKeywordsAndRegex() {
        let meter = EquipmentTextClassifier.classify(ocrLines: ["Zähler NEOZED D02 1978"])
        XCTAssertEqual(meter.category, .meterCabinet)
        XCTAssertTrue(meter.draftFacts.contains { $0.key == "meter_cabinet.fuse_type" && $0.value == "screw" && !$0.isValidated })
        XCTAssertTrue(meter.draftFacts.contains { $0.key == "meter_cabinet.age_class" && $0.value == "pre_1990" })

        let hak = EquipmentTextClassifier.classify(ocrLines: ["HAK NH00 63A"])
        XCTAssertEqual(hak.category, .mainFuseLabel)
        XCTAssertTrue(hak.draftFacts.contains { $0.key == "house_connection.main_fuse_a" && $0.value == "63" })

        let heater = EquipmentTextClassifier.classify(ocrLines: ["Vaillant ecoTEC 18 kW"])
        XCTAssertEqual(heater.category, .heaterNameplate)
        XCTAssertTrue(heater.draftFacts.contains { $0.key == "heating.type" && $0.value == "gas" })

        let roof = EquipmentTextClassifier.classify(ocrLines: [], imageLabels: [("tile_roof", 0.82)])
        XCTAssertEqual(roof.category, .roofOverview)
    }

    func testGemmaResponseParserCleanFencedAndMalformedOutputs() {
        let fenced = """
        ```json
        {"slot_id": "meter_cabinet_open", "confidence": 0.91,
         "summary": "Open electrical cabinet with ceramic screw fuses.",
         "facts": [
           {"key": "meter_cabinet.age_class", "value": "pre_1990", "confidence": 0.85},
           {"key": "brand", "value": "Hager", "confidence": 0.9},
           {"key": "unseen_field", "value": "unknown", "confidence": 0.2},
           {"key": "house_connection.main_fuse_a", "value": "63", "confidence": 0.8}
         ],
         "readable_text": ["NEOZED", "1974"]}
        ```
        """
        let parsed = GemmaResponseParser.parse(rawOutput: fenced)
        XCTAssertEqual(parsed.matchedSlotId, "meter_cabinet_open")
        XCTAssertEqual(parsed.confidence, 0.91, accuracy: 0.001)
        XCTAssertEqual(parsed.draftFacts.count, 3)
        XCTAssertTrue(parsed.draftFacts.allSatisfy { !$0.isValidated })
        XCTAssertEqual(parsed.readableText, ["NEOZED", "1974"])

        let malformed = GemmaResponseParser.parse(rawOutput: "not json at all")
        XCTAssertNil(malformed.matchedSlotId)
        XCTAssertEqual(malformed.category, .other)
        XCTAssertTrue(malformed.draftFacts.isEmpty)
    }

    func testAutoCaptureCoordinatorTriggersRespectsCooldownAndIgnoresUnneeded() async {
        let checklist = AuditChecklist(
            id: "cl-1",
            visitId: "v-1",
            jobTypes: [.pv],
            templateName: "PV",
            fetchedAt: Date(),
            zones: [
                ChecklistZone(
                    id: "z1",
                    title: "Electrical",
                    order: 1,
                    slots: [
                        ChecklistSlot(
                            id: "meter_open", zoneId: "z1", title: "Meter", prompt: "Photo", hint: nil,
                            kind: .photo, required: true, targetCategory: .meterCabinet,
                            factKeys: [], choices: [], unit: nil, status: .pending,
                            capturedPhotoIds: [], textAnswer: nil, selectedChoice: nil,
                            numericAnswer: nil, skipReason: nil
                        )
                    ]
                )
            ]
        )

        let fixedVision = MockOnDeviceVisionEngine(
            fixedResult: VisionRecognitionResult(
                category: .meterCabinet,
                confidence: 0.88,
                draftFacts: [OnDeviceDraftFact(key: "meter_cabinet.age_class", value: "pre_1990", confidence: 0.8)],
                readableText: ["Zähler 1978"],
                latencyMilliseconds: 50,
                engineName: "Mock"
            )
        )

        let coordinator = AutoCaptureCoordinator(
            checklist: checklist,
            visionService: fixedVision,
            cooldownSeconds: 6.0,
            minimumConfidence: 0.60
        )

        var capturedSlotIds: [String] = []
        var firedAlertIds: [String] = []
        coordinator.onEvent = { event in
            switch event {
            case .captured(_, let slotId, _, _, _, _):
                if let slotId { capturedSlotIds.append(slotId) }
            case .triggerAlert(let alert): firedAlertIds.append(alert.id)
            case .coachStateChanged, .debugStatus: break
            }
        }

        let fired1 = await coordinator.evaluateCandidateNow(jpegData: Data([1, 2, 3]), sharpness: 110, at: 10.0)
        XCTAssertTrue(fired1)
        XCTAssertEqual(capturedSlotIds, ["meter_open"])
        XCTAssertEqual(firedAlertIds, ["old_meter_cabinet"])

        // Cooldown blocks second capture within 6s
        let fired2 = await coordinator.evaluateCandidateNow(jpegData: Data([1, 2, 3]), sharpness: 110, at: 13.0)
        XCTAssertFalse(fired2)

        // Category with no pending slot is ignored after cooldown
        var updatedChecklist = checklist
        updatedChecklist.zones[0].slots[0].status = .captured
        coordinator.updateChecklist(updatedChecklist)
        let fired3 = await coordinator.evaluateCandidateNow(jpegData: Data([1, 2, 3]), sharpness: 110, at: 20.0)
        XCTAssertFalse(fired3)
    }

    func testTriggerRuleEvaluatorMatchesAndDeduplicatesAndStaysSilentOnModernHouse() {
        let evaluator = TriggerRuleEvaluator()

        let alerts1 = evaluator.evaluate(facts: [
            "building.year": "1972",
            "roof.material": "corrugated_cement",
            "house_connection.main_fuse_label_captured": "true",
            "meter_cabinet.age_class": "pre_1990",
        ])
        XCTAssertEqual(Set(alerts1.map(\.id)), ["asbestos_suspicion", "main_fuse_unreadable", "old_meter_cabinet"])

        // Deduplicated on second evaluation
        let alertsRepeat = evaluator.evaluate(facts: [
            "building.year": "1972",
            "roof.material": "corrugated_cement",
        ])
        XCTAssertTrue(alertsRepeat.isEmpty)

        // Clean modern house stays silent
        let modernEvaluator = TriggerRuleEvaluator()
        let modernAlerts = modernEvaluator.evaluate(facts: [
            "building.year": "2021",
            "roof.material": "tile",
            "house_connection.main_fuse_label_captured": "true",
            "house_connection.main_fuse_a": "63",
            "meter_cabinet.age_class": "post_2010",
        ])
        XCTAssertTrue(modernAlerts.isEmpty)
    }

    func testOCREngineCapturesForBackendWithoutExposingCategoryOrTagToUser() async {
        let checklist = AuditChecklist(
            id: "cl-ocr",
            visitId: "v-ocr",
            jobTypes: [.pv],
            templateName: "PV",
            fetchedAt: Date(),
            zones: [
                ChecklistZone(
                    id: "z1",
                    title: "Electrical",
                    order: 1,
                    slots: [
                        ChecklistSlot(
                            id: "meter_open", zoneId: "z1", title: "Meter", prompt: "Photo", hint: nil,
                            kind: .photo, required: true, targetCategory: .meterCabinet,
                            factKeys: [], choices: [], unit: nil, status: .pending,
                            capturedPhotoIds: [], textAnswer: nil, selectedChoice: nil,
                            numericAnswer: nil, skipReason: nil
                        )
                    ]
                )
            ]
        )

        let ocrVision = MockOnDeviceVisionEngine(
            fixedResult: VisionRecognitionResult(
                category: .meterCabinet,
                confidence: 0.85,
                draftFacts: [],
                readableText: ["Zähler"],
                latencyMilliseconds: 30,
                engineName: AppleVisionOCREngine.displayName
            )
        )

        let coordinator = AutoCaptureCoordinator(
            checklist: checklist,
            visionService: ocrVision,
            cooldownSeconds: 6.0,
            minimumConfidence: 0.60
        )

        var capturedSlotId: String? = "sentinel"
        var capturedLabel: String? = "sentinel"
        var capturedCategory: EquipmentCategory = .meterCabinet

        coordinator.onEvent = { event in
            if case .captured(_, let slotId, let subjectLabel, let category, _, _) = event {
                capturedSlotId = slotId
                capturedLabel = subjectLabel
                capturedCategory = category
            }
        }

        let fired = await coordinator.evaluateCandidateNow(jpegData: Data([1, 2, 3]), sharpness: 120, at: 10.0)
        XCTAssertTrue(fired)
        XCTAssertNil(capturedSlotId)
        XCTAssertNil(capturedLabel)
        XCTAssertEqual(capturedCategory, .other)
    }
}
