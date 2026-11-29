import XCTest
@testable import SiteVisit

final class ChecklistModelsTests: XCTestCase {
    func testResolveBaseURLAndWebSocketConversion() throws {
        let httpURL = try AppConfig.resolveBaseURL("http://127.0.0.1:8000/")
        XCTAssertEqual(httpURL.absoluteString, "http://127.0.0.1:8000")

        let wsURL = try AppConfig.resolveWebSocketURL(base: httpURL, path: "/api/voice/live")
        XCTAssertEqual(wsURL.absoluteString, "ws://127.0.0.1:8000/api/voice/live")

        let httpsURL = try AppConfig.resolveBaseURL("https://demo.example.com")
        let wssURL = try AppConfig.resolveWebSocketURL(base: httpsURL, path: "api/voice/live")
        XCTAssertEqual(wssURL.absoluteString, "wss://demo.example.com/api/voice/live")
    }

    func testResolveBaseURLRejectsInvalidSchemes() {
        XCTAssertThrowsError(try AppConfig.resolveBaseURL("ftp://127.0.0.1:8000"))
        XCTAssertThrowsError(try AppConfig.resolveBaseURL(""))
    }

    func testDecodeVoiceNoteAutofillResponseWithMixedItemValues() throws {
        let json = """
        {
          "transcript_text": "Warmwasser läuft über einen kleinen Durchlauferhitzer.",
          "segments": [
            {"segment": 0, "speaker": "consultant", "start_s": 0.0, "stop_s": 2.4, "text": "Warmwasser läuft über einen kleinen Durchlauferhitzer."}
          ],
          "voice_engine": "gradium-sdk",
          "residency": "region=eu",
          "copilot_reply": "Verstanden, habe ich notiert.",
          "autofill": {
            "updated_item_ids": ["item-checkbox"],
            "conflict_item_ids": [],
            "skipped_locked_item_ids": [],
            "rejected_ungrounded_count": 0,
            "engine": "gemini:gemini-2.5-flash",
            "missing_required_titles": ["Meter cabinet"],
            "visit": {
              "visit_id": "lindenweg-7",
              "template_id": "modular_starter",
              "checklist_type": "h360Offer",
              "revision": 2,
              "created_at": "2026-11-28T20:00:00Z",
              "updated_at": "2026-11-28T20:01:00Z",
              "template": {
                "id": "modular_starter",
                "name": "Modular Starter",
                "type": "h360Offer",
                "version": "1.0",
                "source": "builtin",
                "blocks": [
                  {
                    "name": "Heat pump",
                    "segments": [
                      {
                        "name": "Hot Water",
                        "items": [
                          {
                            "id": "item-checkbox",
                            "type": "Checkbox",
                            "title": "Hot water",
                            "required": true,
                            "parts": [{"id": "part-1", "text": "Instantaneous water heater"}]
                          },
                          {
                            "id": "item-radio",
                            "type": "Radio",
                            "title": "Listed building",
                            "required": false,
                            "parts": [{"id": "part-no", "text": "No"}]
                          }
                        ]
                      }
                    ]
                  }
                ]
              },
              "items": {
                "item-checkbox": {
                  "item_id": "item-checkbox",
                  "item_type": "Checkbox",
                  "block_name": "Heat pump",
                  "segment_name": "Hot Water",
                  "title": "Hot water",
                  "required": true,
                  "source_hint": "both",
                  "fillable_by_ai": true,
                  "status": "filled",
                  "value": ["Instantaneous water heater"],
                  "selected_part_id": null,
                  "selected_part_ids": ["part-1"],
                  "text_value": null,
                  "attachment_ids": [],
                  "confidence": 0.92,
                  "evidence": [
                    {
                      "type": "transcript",
                      "fact_id": "t0-1",
                      "segment": 0,
                      "speaker": "consultant",
                      "quote": "Durchlauferhitzer"
                    }
                  ],
                  "note": null,
                  "source": "pipeline",
                  "locked_by_user": false,
                  "updated_at": "2026-11-28T20:01:00Z"
                },
                "item-radio": {
                  "item_id": "item-radio",
                  "item_type": "Radio",
                  "block_name": "Heat pump",
                  "segment_name": "Hot Water",
                  "title": "Listed building",
                  "required": false,
                  "source_hint": "transcript",
                  "fillable_by_ai": true,
                  "status": "filled",
                  "value": "No",
                  "selected_part_id": "part-no",
                  "selected_part_ids": [],
                  "text_value": null,
                  "attachment_ids": [],
                  "confidence": 0.95,
                  "evidence": [],
                  "note": null,
                  "source": "pipeline",
                  "locked_by_user": false,
                  "updated_at": "2026-11-28T20:01:00Z"
                }
              },
              "flags": [],
              "transcript_segments": [],
              "summary": {
                "total_active_items": 2,
                "filled_items": 2,
                "missing_items": 0,
                "conflict_items": 0,
                "needs_human_items": 0,
                "required_missing_items": 0,
                "completion_pct": 100.0,
                "open_flags_count": 0
              }
            }
          }
        }
        """

        let decoded = try JSONDecoder().decode(VoiceNoteAutofillResponse.self, from: Data(json.utf8))
        XCTAssertEqual(decoded.voiceEngine, "gradium-sdk")
        XCTAssertEqual(decoded.autofill.updatedItemIds, ["item-checkbox"])
        XCTAssertEqual(
            decoded.autofill.visit.items["item-checkbox"]?.value,
            .strings(["Instantaneous water heater"])
        )
        XCTAssertEqual(
            decoded.autofill.visit.items["item-radio"]?.value,
            .string("No")
        )
        XCTAssertEqual(
            decoded.autofill.visit.items["item-checkbox"]?.evidence.first?.quote,
            "Durchlauferhitzer"
        )
    }

    func testBuildAudioMultipartBodyContainsFieldsAndWavBytes() {
        let wav = Data("RIFFtestWAVE".utf8)
        let result = SiteVisitAPI.buildAudioMultipartBody(
            wavData: wav,
            filename: "voice_note.wav",
            fields: [("language", "de"), ("speaker", "consultant")],
            boundary: "TESTBOUNDARY"
        )
        XCTAssertEqual(result.contentType, "multipart/form-data; boundary=TESTBOUNDARY")
        let bodyString = String(decoding: result.body, as: UTF8.self)
        XCTAssertTrue(bodyString.contains("name=\"language\"\r\n\r\nde"))
        XCTAssertTrue(bodyString.contains("filename=\"voice_note.wav\""))
        XCTAssertTrue(bodyString.contains("RIFFtestWAVE"))
        XCTAssertTrue(bodyString.hasSuffix("--TESTBOUNDARY--\r\n"))
    }
}
