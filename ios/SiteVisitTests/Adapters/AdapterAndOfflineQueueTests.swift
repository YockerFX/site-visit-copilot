import XCTest
import ImageIO
import UniformTypeIdentifiers
import UIKit
@testable import SiteVisit

final class AdapterAndOfflineQueueTests: XCTestCase {
    func testVisitAdapterMapsSummaryAndSilentByDefaultBrief() throws {
        let summaryJSON = """
        {
          "visit_id": "v-100",
          "checklist_id": "cl-100",
          "street_address": "Neubauweg 4",
          "postal_code": "86159",
          "city": "Augsburg",
          "project_scope": ["pv", "wallbox"],
          "open_flags_count": 0,
          "post_visit_action": null
        }
        """.data(using: .utf8)!

        let summaryDTO = try JSONDecoder().decode(VisitSummaryDTO.self, from: summaryJSON)
        let summary = VisitAdapter.mapVisitSummary(summaryDTO)
        XCTAssertEqual(summary.id, "v-100")
        XCTAssertEqual(summary.jobTypes, [.pv, .wallbox])
        XCTAssertEqual(summary.status, .notStarted)

        let checklistYJSON = """
        {
          "contract_version": "1.0.0",
          "visit_id": "v-100",
          "checklist_id": "cl-100",
          "intake": {
            "project_scope": ["heat_pump"],
            "job_description": "First heat pump visit"
          },
          "d3_insights": []
        }
        """.data(using: .utf8)!

        let checklistYDTO = try JSONDecoder().decode(ChecklistYDTO.self, from: checklistYJSON)
        let brief = VisitAdapter.mapObjectBrief(checklistYDTO)
        XCTAssertTrue(brief.priorRiskHints.isEmpty)
        XCTAssertFalse(brief.hasCollectedData)
        XCTAssertTrue(brief.isFirstTechnicalVisit)
    }

    func testChecklistAdapterMapsPacketAndChecklistYWithEquipmentCategories() throws {
        let packetJSON = """
        {
          "visit_id": "v-200",
          "checklist_id": "cl-200",
          "template_name": "PV + HP",
          "job_types": ["pv", "heat_pump"],
          "form": {
            "zones": [
              {
                "id": "z1",
                "title": "Electrical",
                "order": 1,
                "slots": [
                  {"id": "meter_cabinet_open", "title": "Meter Cabinet", "kind": "photo", "required": true},
                  {"id": "main_fuse_label", "title": "Main Fuse", "kind": "photo", "required": true}
                ]
              }
            ]
          }
        }
        """.data(using: .utf8)!

        let packetDTO = try JSONDecoder().decode(VisitPacketDTO.self, from: packetJSON)
        let checklist = ChecklistAdapter.mapPacket(packetDTO)
        XCTAssertEqual(checklist.zones.count, 1)
        XCTAssertEqual(checklist.allSlots[0].targetCategory, .meterCabinet)
        XCTAssertEqual(checklist.allSlots[1].targetCategory, .mainFuseLabel)
    }

    func testVerificationAdapterCombinesFollowUpsAndOpenFlags() {
        let followUps = [
            FollowUpDTO(id: "fu-1", item_id: nil, slot_id: "meter_cabinet_open", zone_id: "z1", kind: "retake", prompt_de: "Schärfer fotografieren", prompt: "Retake meter photo", reason: "blurry", why_de: nil, priority: 1, answer_type: "photo", choices: nil),
            FollowUpDTO(id: "fu-2", item_id: nil, slot_id: "hak_photo", zone_id: "z1", kind: "photo", prompt_de: nil, prompt: "Capture HAK", reason: "missing", why_de: nil, priority: 1, answer_type: "photo", choices: nil),
        ]
        let flags = [
            FlagDTO(flag_id: "fl-1", reason: "asbestos", severity: "critical", title: "Possible asbestos", detail: "Take edge photo", item_id: nil, part_id: nil, status: "open"),
            FlagDTO(flag_id: "fl-2", reason: "done", severity: "info", title: "Resolved item", detail: nil, item_id: nil, part_id: nil, status: "resolved"),
        ]

        let result = VerificationAdapter.mapVerificationResult(visitId: "v-1", followUps: followUps, flags: flags)
        XCTAssertEqual(result.outcome, .actionRequired)
        XCTAssertEqual(result.retakeIssues.count, 1)
        XCTAssertEqual(result.missingIssues.count, 1)
        XCTAssertEqual(result.riskAndConflictIssues.count, 1)
    }

    func testSyncBatchEncoderPreservesPrimitiveTypesAndUntrustedDraftFacts() {
        let checklist = AuditChecklist(
            id: "cl-1",
            visitId: "v-1",
            jobTypes: [.pv],
            templateName: "PV",
            fetchedAt: Date(),
            zones: [
                ChecklistZone(id: "z1", title: "Z1", order: 1, slots: [
                    ChecklistSlot(id: "s-num", zoneId: "z1", title: "Cable", prompt: "", hint: nil, kind: .number, required: false, targetCategory: nil, factKeys: [], choices: [], unit: "m", status: .captured, capturedPhotoIds: [], textAnswer: nil, selectedChoice: nil, numericAnswer: 12.5, skipReason: nil),
                    ChecklistSlot(id: "s-bool", zoneId: "z1", title: "Free space", prompt: "", hint: nil, kind: .choice, required: false, targetCategory: nil, factKeys: [], choices: ["Yes", "No"], unit: nil, status: .captured, capturedPhotoIds: [], textAnswer: nil, selectedChoice: "Yes", numericAnswer: nil, skipReason: nil),
                    ChecklistSlot(id: "s-choice", zoneId: "z1", title: "Roof", prompt: "", hint: nil, kind: .choice, required: false, targetCategory: nil, factKeys: [], choices: ["Clay Tile"], unit: nil, status: .captured, capturedPhotoIds: [], textAnswer: nil, selectedChoice: "Clay Tile", numericAnswer: nil, skipReason: nil),
                ])
            ]
        )

        let fact = OnDeviceDraftFact(key: "meter_cabinet.age_class", value: "pre_1990", confidence: 0.82, isValidated: true)
        let batch = SyncBatchEncoder.buildBatch(
            clientBatchId: "batch-1",
            checklist: checklist,
            photos: [],
            audioNotes: [],
            draftFacts: [fact]
        )

        XCTAssertEqual(batch.answers.first { $0.slot_id == "s-num" }?.value, .number(12.5))
        XCTAssertEqual(batch.answers.first { $0.slot_id == "s-bool" }?.value, .bool(true))
        XCTAssertEqual(batch.answers.first { $0.slot_id == "s-choice" }?.value, .string("Clay Tile"))
        XCTAssertEqual(batch.draft_facts.first?.source, "on_device")
        XCTAssertEqual(batch.draft_facts.first?.validated, false)
    }

    func testImageHygieneStripsEXIFAndRejectsAppleDoubleFilenames() throws {
        XCTAssertThrowsError(try ImageHygiene.validateFilename("._IMG_0001.jpg")) { error in
            XCTAssertEqual(error as? ImageHygieneError, .appleDoubleFilenameRejected("._IMG_0001.jpg"))
        }

        let jpegWithGPS = try makeTestJPEGWithEXIF()
        XCTAssertTrue(ImageHygiene.hasEXIFOrGPSMetadata(jpegWithGPS))

        let cleaned = try ImageHygiene.sanitizeJPEG(data: jpegWithGPS)
        XCTAssertGreaterThan(cleaned.count, 100)
        XCTAssertNotNil(UIImage(data: cleaned))
        XCTAssertFalse(ImageHygiene.hasEXIFOrGPSMetadata(cleaned))
    }

    func testOfflineQueuePersistsJobsPreservesClientUUIDAndMarksSynced() async throws {
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-q-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        let store = LocalStorageStore(rootURL: tempRoot)
        let queue1 = DefaultOfflineQueueService(store: store, startNetworkMonitor: false, transport: { _ in false })

        let jpeg = try makeTestJPEGWithEXIF()
        let photo = try await queue1.enqueuePhoto(
            visitId: "v-1",
            slotId: "meter_cabinet_open",
            jpegData: jpeg,
            filename: "meter.jpg",
            category: .meterCabinet,
            source: .manualCamera,
            sharpnessScore: 100
        )

        let snapPending = await queue1.currentSnapshot()
        XCTAssertEqual(snapPending.pendingCount, 1)

        // Re-instantiate queue against same disk folder and verify UUID persisted + syncs on ACK
        var seenIds: [String] = []
        let ackLock = NSLock()
        let queue2 = DefaultOfflineQueueService(store: store, startNetworkMonitor: false) { job in
            ackLock.withLock { seenIds.append(job.id) }
            return true
        }
        await queue2.flushPendingJobs()

        let snapAfter = await queue2.currentSnapshot()
        XCTAssertEqual(snapAfter.pendingCount, 0)
        XCTAssertEqual(seenIds, [photo.id])
    }

    func testOfflineQueueMarksJobFailedWithBackoffWhenTransportThrows() async throws {
        struct TransportDown: Error {}
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-q-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        var attempts = 0
        let lock = NSLock()
        let queue = DefaultOfflineQueueService(store: LocalStorageStore(rootURL: tempRoot), startNetworkMonitor: false) { _ in
            lock.withLock { attempts += 1 }
            throw TransportDown()
        }
        _ = try await queue.enqueuePhoto(
            visitId: "v-1",
            slotId: "meter_cabinet_open",
            jpegData: try makeTestJPEGWithEXIF(),
            filename: "meter.jpg",
            category: .meterCabinet,
            source: .manualCamera,
            sharpnessScore: 100
        )

        let beforeFlush = Date()
        await queue.flushPendingJobs()

        let jobs = await queue.allJobs()
        let job = try XCTUnwrap(jobs.first)
        XCTAssertEqual(job.state, .failed)
        XCTAssertEqual(job.attemptCount, 1)
        let retryAt = try XCTUnwrap(job.nextRetryAt)
        XCTAssertGreaterThan(retryAt, beforeFlush)

        // A second flush before nextRetryAt must not hit the transport again.
        await queue.flushPendingJobs()
        XCTAssertEqual(lock.withLock { attempts }, 1)
        let snapshot = await queue.currentSnapshot()
        XCTAssertEqual(snapshot.failedCount, 1)
    }

    @MainActor
    func testOfflineQueuePreservesWavExtensionAndSyncBatchIncludesTranscript() async throws {
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-wav-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        let store = LocalStorageStore(rootURL: tempRoot)
        let queue = DefaultOfflineQueueService(store: store, startNetworkMonitor: false, transport: { _ in false })

        let recorder = MockAudioRecorderService()
        let wavURL = try await recorder.startRecording(visitId: "v-wav")
        XCTAssertEqual(wavURL.pathExtension.lowercased(), "wav")
        let wavBytes = try Data(contentsOf: wavURL)
        XCTAssertEqual(String(data: wavBytes.prefix(4), encoding: .ascii), "RIFF")
        XCTAssertEqual(String(data: wavBytes[8..<12], encoding: .ascii), "WAVE")

        let recorded = try await recorder.stopRecording(visitId: "v-wav", zoneId: "z1", slotId: nil)
        let queued = try await queue.enqueueAudio(
            visitId: "v-wav",
            zoneId: recorded.zoneId,
            slotId: recorded.slotId,
            sourceURL: URL(fileURLWithPath: recorded.localFilePath),
            durationSeconds: recorded.durationSeconds,
            transcriptPreview: "Alte Schraubsicherungen im Zählerschrank."
        )

        XCTAssertEqual(URL(fileURLWithPath: queued.localFilePath).pathExtension.lowercased(), "wav")
        let jobs = await queue.allJobs()
        XCTAssertEqual(jobs.count, 1)
        XCTAssertTrue(jobs[0].filename.hasSuffix(".wav"))

        let checklist = AuditChecklist(
            id: "cl-wav",
            visitId: "v-wav",
            jobTypes: [.pv],
            templateName: "PV",
            fetchedAt: Date(),
            zones: []
        )
        let batch = SyncBatchEncoder.buildBatch(
            clientBatchId: "b-wav",
            checklist: checklist,
            photos: [],
            audioNotes: [queued],
            draftFacts: []
        )
        XCTAssertEqual(batch.audio.count, 1)
        XCTAssertTrue(batch.audio[0].filename.hasSuffix(".wav"))
        XCTAssertEqual(batch.audio[0].transcript, "Alte Schraubsicherungen im Zählerschrank.")
    }

    func testMockVisitServiceSeedsThreeDemoVisitsAndPersistsChecklists() async throws {
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-mock-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        let service = MockVisitService(store: LocalStorageStore(rootURL: tempRoot))
        let visits = try await service.fetchVisits()
        XCTAssertEqual(visits.count, 3)

        let firstVisitBrief = try await service.fetchObjectBrief(visitId: "demo-sonnenallee")
        XCTAssertFalse(firstVisitBrief.hasCollectedData)

        let lindenweg = visits.first { $0.id == "demo-lindenweg" }!
        let checklist = try await service.fetchAndLockChecklist(for: lindenweg)
        let loaded = await service.loadPersistedChecklist(visitId: lindenweg.id)
        XCTAssertEqual(checklist.id, loaded?.id)

        let review = try await service.submitAudit(
            visitId: lindenweg.id,
            checklist: checklist,
            photos: [],
            audioNotes: [],
            draftFacts: []
        )
        XCTAssertEqual(review.outcome, .actionRequired)
        XCTAssertFalse(review.retakeIssues.isEmpty)
        XCTAssertFalse(review.missingIssues.isEmpty)
        XCTAssertFalse(review.riskAndConflictIssues.isEmpty)
    }

    func testChecklistYBackendContractDecodesBlocksPartsAndEvidence() throws {
        let backendJSON = """
        {
          "contract_version": "1.0.0",
          "visit_id": "demo-lindenweg",
          "checklist_id": "reonic_h360_offer_en",
          "visit_revision": 4,
          "intake": {
            "postal_code": "86150",
            "construction_year": 1968,
            "era_bucket": "1958_1968",
            "project_scope": ["pv", "battery", "heat_pump"],
            "building_type": "sfh",
            "street_address": "Lindenweg 7",
            "city": "Augsburg",
            "homeowner_name": "Familie Weber"
          },
          "blocks": [
            {
              "block_index": 0,
              "name": "Roof & Exterior",
              "visible": true,
              "segments": [
                {
                  "segment_index": 0,
                  "name": "Roof",
                  "visible": true,
                  "items": [
                    {
                      "item_id": "item-roof-tile",
                      "item_type": "Radio",
                      "title": "Roof tile type",
                      "required": true,
                      "visible": true,
                      "status": "filled",
                      "item_revision": 2,
                      "selected_part_id": "part-frankfurt",
                      "confidence": 0.93,
                      "parts": [
                        {"part_id": "part-flat", "label": "Flat tile", "required": false, "status": "missing"},
                        {"part_id": "part-frankfurt", "label": "Frankfurt pan tile", "required": false, "status": "filled"}
                      ],
                      "provenance": [
                        {"source_type": "photo", "source_id": "photo-1", "label": "Roof close-up", "photo_id": "photo-1", "confidence": 0.93}
                      ]
                    },
                    {
                      "item_id": "item-hak-img",
                      "item_type": "Image",
                      "title": "Service connection box",
                      "required": true,
                      "visible": true,
                      "status": "missing",
                      "parts": [
                        {"part_id": "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0", "label": "Service connection box", "required": true, "status": "missing", "attachment_ids": []}
                      ]
                    }
                  ]
                }
              ]
            }
          ],
          "flags": [
            {
              "flag_id": "flag-asbestos",
              "reason": "hazard",
              "severity": "critical",
              "title": "Suspect asbestos garage roof",
              "detail": "Verify corrugated roof before mounting.",
              "status": "open"
            }
          ],
          "d3_insights": []
        }
        """.data(using: .utf8)!

        let dto = try JSONDecoder().decode(ChecklistYDTO.self, from: backendJSON)
        let checklist = ChecklistAdapter.mapChecklistY(dto)
        XCTAssertEqual(checklist.zones.count, 1)
        XCTAssertEqual(checklist.zones[0].title, "Roof & Exterior")
        XCTAssertEqual(checklist.allSlots.count, 2)

        let tileSlot = checklist.allSlots[0]
        XCTAssertEqual(tileSlot.kind, .choice)
        XCTAssertEqual(tileSlot.selectedChoice, "Frankfurt pan tile")
        XCTAssertEqual(tileSlot.status, .verified)
        XCTAssertEqual(tileSlot.evidencePhotoId, "photo-1")

        let hakSlot = checklist.allSlots[1]
        XCTAssertEqual(hakSlot.kind, .photo)
        XCTAssertEqual(hakSlot.id, "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0")
        XCTAssertEqual(hakSlot.targetCategory, .houseConnectionBox)

        let brief = VisitAdapter.mapObjectBrief(dto)
        XCTAssertEqual(brief.openFlags.count, 1)
        XCTAssertEqual(brief.openFlags[0].severity, .critical)
    }

    func testReadinessReportAdapterMapsBlockingAndWarnings() throws {
        let json = """
        {
          "visit_id": "demo-lindenweg",
          "visit_revision": 5,
          "is_ready_to_leave": false,
          "recommended_action": "capture_missing_photos",
          "summary_message": "1 required photo still missing.",
          "completion_pct": 62.5,
          "total_items": 40,
          "filled_items": 25,
          "missing_required_items": 2,
          "missing_required_photos": 1,
          "open_conflicts": 1,
          "open_critical_flags": 1,
          "pending_photo_analysis": 0,
          "blocking_issues": [
            {
              "issue_id": "flag:asbestos",
              "severity": "critical",
              "category": "hazard",
              "title": "Suspect asbestos roof",
              "detail": "Check garage roof.",
              "item_id": null,
              "part_id": null,
              "flag_id": "asbestos",
              "blocking": true
            }
          ],
          "warnings": [],
          "submission_status": "in_progress"
        }
        """.data(using: .utf8)!

        let report = try JSONDecoder().decode(ReadinessReportDTO.self, from: json)
        let result = VerificationAdapter.mapReadinessReport(report)
        XCTAssertEqual(result.outcome, .actionRequired)
        XCTAssertTrue(result.hasBlockingIssues)
        XCTAssertEqual(result.riskAndConflictIssues.count, 1)
    }

    private func makeTestJPEGWithEXIF() throws -> Data {
        let colorSpace = CGColorSpaceCreateDeviceRGB()
        let context = CGContext(
            data: nil,
            width: 32,
            height: 32,
            bitsPerComponent: 8,
            bytesPerRow: 0,
            space: colorSpace,
            bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
        )!
        context.setFillColor(red: 0.2, green: 0.5, blue: 0.8, alpha: 1)
        context.fill(CGRect(x: 0, y: 0, width: 32, height: 32))
        let cgImage = context.makeImage()!

        let out = NSMutableData()
        let dest = CGImageDestinationCreateWithData(out, UTType.jpeg.identifier as CFString, 1, nil)!
        let props: [CFString: Any] = [
            kCGImagePropertyGPSDictionary: [
                kCGImagePropertyGPSLatitude: 48.3705,
                kCGImagePropertyGPSLongitude: 10.8978,
            ],
            kCGImagePropertyExifDictionary: [
                kCGImagePropertyExifUserComment: "Secret GPS Test"
            ],
        ]
        CGImageDestinationAddImage(dest, cgImage, props as CFDictionary)
        XCTAssertTrue(CGImageDestinationFinalize(dest))
        return out as Data
    }
}
