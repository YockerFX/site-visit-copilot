import CoreGraphics
import XCTest
@testable import SiteVisit

@MainActor
final class CustomerSignatureBundleTests: XCTestCase {
    private func makeChecklist(markElectricalDone: Bool) -> AuditChecklist {
        AuditChecklist(
            id: "cl-sig-test",
            visitId: "v-sig",
            jobTypes: [.pv, .heatPump],
            templateName: "PV + Heat Pump",
            fetchedAt: Date(),
            zones: [
                ChecklistZone(
                    id: "zone_roof",
                    title: "Roof & Exterior",
                    order: 1,
                    slots: [
                        ChecklistSlot(
                            id: "roof_overview",
                            zoneId: "zone_roof",
                            title: "Main Roof Overview",
                            prompt: "Capture roof",
                            hint: nil,
                            kind: .photo,
                            required: true,
                            targetCategory: .roofOverview,
                            factKeys: [],
                            choices: [],
                            unit: nil,
                            status: .pending,
                            capturedPhotoIds: [],
                            textAnswer: nil,
                            selectedChoice: nil,
                            numericAnswer: nil,
                            skipReason: nil
                        ),
                    ]
                ),
                ChecklistZone(
                    id: "zone_electrical",
                    title: "Basement & Electrical",
                    order: 2,
                    slots: [
                        ChecklistSlot(
                            id: "meter_open",
                            zoneId: "zone_electrical",
                            title: "Meter Cabinet",
                            prompt: "Capture meter",
                            hint: nil,
                            kind: .photo,
                            required: true,
                            targetCategory: .meterCabinet,
                            factKeys: [],
                            choices: [],
                            unit: nil,
                            status: markElectricalDone ? .captured : .pending,
                            capturedPhotoIds: markElectricalDone ? ["p-1"] : [],
                            textAnswer: nil,
                            selectedChoice: nil,
                            numericAnswer: nil,
                            skipReason: nil
                        ),
                    ]
                ),
            ]
        )
    }

    func testBuildStepsSelectsCompletedZonesWhenPresentAndFallsBackToAllZonesWhenEmpty() {
        let emptyChecklist = makeChecklist(markElectricalDone: false)
        let fallbackSteps = SignableBundleStep.buildSteps(from: emptyChecklist, photos: [])
        XCTAssertEqual(fallbackSteps.map(\.id), ["zone_roof", "zone_electrical"])
        XCTAssertEqual(fallbackSteps.map(\.index), [1, 2])

        let partialChecklist = makeChecklist(markElectricalDone: true)
        let completedSteps = SignableBundleStep.buildSteps(from: partialChecklist, photos: [])
        XCTAssertEqual(completedSteps.map(\.id), ["zone_electrical"])
        XCTAssertEqual(completedSteps.first?.title, "Basement & Electrical")
        XCTAssertEqual(completedSteps.first?.completedItemCount, 1)
    }

    func testSignatureRendererProducesValidPNGForDrawnStrokes() {
        XCTAssertNil(SignatureRenderer.renderPNG(strokes: []))

        let stroke = SignatureStroke(points: [
            CGPoint(x: 20, y: 80),
            CGPoint(x: 80, y: 40),
            CGPoint(x: 150, y: 95),
            CGPoint(x: 220, y: 60),
        ])
        let data = SignatureRenderer.renderPNG(strokes: [stroke], canvasSize: CGSize(width: 400, height: 180))
        XCTAssertNotNil(data)
        // PNG magic header bytes: 89 50 4E 47
        XCTAssertEqual(Array((data ?? Data()).prefix(4)), [0x89, 0x50, 0x4E, 0x47])
    }

    func testAuditSessionPersistsAndReloadsCustomerSignaturesAndDecodesLegacySnapshots() async throws {
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-sig-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        let store = LocalStorageStore(rootURL: tempRoot)
        let mockService = MockVisitService(store: store)
        let offlineQueue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false)
        let vm = AuditSessionViewModel(
            visitId: "v-sig",
            initialMode: .manual,
            checklist: makeChecklist(markElectricalDone: true),
            checklistService: mockService,
            offlineQueue: offlineQueue,
            cameraService: MockCameraService(),
            audioRecorder: MockAudioRecorderService(),
            visionService: MockOnDeviceVisionEngine()
        )

        let png = try XCTUnwrap(SignatureRenderer.renderPNG(strokes: [
            SignatureStroke(points: [CGPoint(x: 10, y: 10), CGPoint(x: 90, y: 45)])
        ]))
        let savedURL = try await store.writeMedia(data: png, clientId: "sig-test", fileExtension: "png")

        let record = StepSignatureRecord(
            id: "sig-1",
            visitId: "v-sig",
            stepId: "zone_electrical",
            stepTitle: "Basement & Electrical",
            signerName: "Familie Weber",
            signedAt: Date(),
            localImagePath: savedURL.path,
            strokeCount: 1
        )
        await vm.saveCustomerSignatures([record])

        let snapshot = await offlineQueue.loadSessionSnapshot(visitId: "v-sig")
        XCTAssertEqual(snapshot?.customerSignatures.count, 1)
        XCTAssertEqual(snapshot?.customerSignatures.first?.signerName, "Familie Weber")

        // Backwards-compatibility: legacy snapshot JSON without `customerSignatures` key decodes cleanly.
        let legacyJSON = Data("""
        {
          "visitId": "v-legacy",
          "capturedPhotos": [],
          "audioNotes": [],
          "draftFacts": []
        }
        """.utf8)
        let decoded = try JSONDecoder().decode(AuditSessionSnapshot.self, from: legacyJSON)
        XCTAssertEqual(decoded.visitId, "v-legacy")
        XCTAssertTrue(decoded.customerSignatures.isEmpty)
    }
}
