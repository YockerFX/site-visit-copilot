import XCTest
@testable import SiteVisit

final class UXFlowTests: XCTestCase {
    private func makeSlot(
        id: String,
        zoneId: String = "z1",
        title: String,
        kind: SlotKind = .photo,
        required: Bool,
        status: SlotStatus = .pending
    ) -> ChecklistSlot {
        ChecklistSlot(
            id: id,
            zoneId: zoneId,
            title: title,
            prompt: "Capture \(title)",
            hint: nil,
            kind: kind,
            required: required,
            targetCategory: nil,
            factKeys: [],
            choices: kind == .choice ? ["Option A", "Option B"] : [],
            unit: nil,
            status: status,
            capturedPhotoIds: [],
            textAnswer: nil,
            selectedChoice: nil,
            numericAnswer: nil,
            skipReason: nil
        )
    }

    private func makeChecklist() -> AuditChecklist {
        AuditChecklist(
            id: "cl-ux",
            visitId: "v-ux",
            jobTypes: [.pv, .heatPump],
            templateName: "UX Test",
            fetchedAt: Date(),
            zones: [
                ChecklistZone(
                    id: "z2",
                    title: "Heating",
                    order: 2,
                    slots: [
                        makeSlot(id: "opt_notes", zoneId: "z2", title: "Optional Notes", kind: .freetext, required: false),
                        makeSlot(id: "req_boiler", zoneId: "z2", title: "Boiler Room", required: true),
                    ]
                ),
                ChecklistZone(
                    id: "z1",
                    title: "Electrical",
                    order: 1,
                    slots: [
                        makeSlot(id: "opt_cable", zoneId: "z1", title: "Cable Route", kind: .number, required: false),
                        makeSlot(id: "req_meter", zoneId: "z1", title: "Meter cabinet", required: true),
                        makeSlot(id: "req_hak", zoneId: "z1", title: "House connection box", required: true),
                    ]
                ),
            ]
        )
    }

    // MARK: - Step Ordering (required first, skip with reason)

    func testStepOrderingPutsRequiredSlotsFirstByZoneOrder() {
        let checklist = makeChecklist()
        let ordered = GuidedStepPlanner.orderedSlots(from: checklist)
        XCTAssertEqual(
            ordered.map(\.id),
            ["req_meter", "req_hak", "req_boiler", "opt_cable", "opt_notes"]
        )
        XCTAssertEqual(GuidedStepPlanner.nextActionableSlot(in: checklist)?.id, "req_meter")
    }

    @MainActor
    func testSkipWithReasonRecordsReasonAndAdvancesToNextRequiredSlot() async {
        let tempRoot = FileManager.default.temporaryDirectory.appendingPathComponent("sitevisit-ux-skip-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: tempRoot) }

        let store = LocalStorageStore(rootURL: tempRoot)
        let mockService = MockVisitService(store: store)
        let queue = DefaultOfflineQueueService(
            store: store,
            startNetworkMonitor: false,
            transport: LiveUploadJobTransport.makeMockTransport()
        )

        let vm = AuditSessionViewModel(
            visitId: "v-ux",
            initialMode: .auto,
            checklist: makeChecklist(),
            checklistService: mockService,
            offlineQueue: queue,
            cameraService: MockCameraService(),
            audioRecorder: MockAudioRecorderService(),
            visionService: MockOnDeviceVisionEngine()
        )

        XCTAssertEqual(vm.currentStepSlot?.id, "req_meter")

        await vm.skipSlot(slotId: "req_meter", reason: "Room locked")

        let skipped = vm.checklist.allSlots.first { $0.id == "req_meter" }
        XCTAssertEqual(skipped?.status, .skipped)
        XCTAssertEqual(skipped?.skipReason, "Room locked")
        XCTAssertEqual(vm.currentStepSlot?.id, "req_hak")
        XCTAssertEqual(vm.stepProgress.completed, 1)
        XCTAssertEqual(vm.stepProgress.total, 3)
    }

    // MARK: - Status Strip Formatting

    func testStatusStripShowsAllSavedOrSendingWithIconAndWord() {
        let saved = GuidedStepPlanner.statusStrip(
            completed: 7,
            total: 12,
            snapshot: SyncQueueSnapshot(isOnline: true, pendingCount: 0, syncingCount: 0, failedCount: 0, lastSyncedAt: Date())
        )
        XCTAssertEqual(saved.text, "7 of 12 · All saved")
        XCTAssertFalse(saved.systemImage.isEmpty)

        let sending = GuidedStepPlanner.statusStrip(
            completed: 7,
            total: 12,
            snapshot: SyncQueueSnapshot(isOnline: true, pendingCount: 2, syncingCount: 1, failedCount: 0, lastSyncedAt: nil)
        )
        XCTAssertEqual(sending.text, "7 of 12 · 3 sending")
        XCTAssertEqual(sending.tone, .sending)
    }

    // MARK: - Gate Text Built From Followups (Pure Function)

    func testGateSummaryTextBuildsPlainEnglishSummaryFromFollowUps() {
        let issues = [
            VerificationIssue(
                id: "missing-hak",
                kind: .missingItem,
                severity: .warning,
                title: "house connection box photo",
                instruction: "Take a photo of the house connection box",
                reasonDetail: nil,
                slotId: "hak_photo",
                zoneId: "z1",
                itemId: nil,
                photoId: nil,
                blocking: true,
                isResolved: false,
                priority: 2
            ),
            VerificationIssue(
                id: "missing-hw",
                kind: .missingItem,
                severity: .info,
                title: "hot-water answer",
                instruction: "Answer hot water source",
                reasonDetail: nil,
                slotId: "heating_notes",
                zoneId: "z2",
                itemId: nil,
                photoId: nil,
                blocking: false,
                isResolved: false,
                priority: 4
            ),
            VerificationIssue(
                id: "conflict-hw",
                kind: .conflict,
                severity: .warning,
                title: "hot water conflict",
                instruction: "the photo and your note disagree about hot water",
                reasonDetail: nil,
                slotId: "heating_notes",
                zoneId: "z2",
                itemId: nil,
                photoId: nil,
                blocking: false,
                isResolved: false,
                priority: 3,
                choices: ["150 L tank", "Instantaneous heater"]
            ),
        ]

        let summary = LeaveSiteGateBuilder.gateSummaryText(from: issues)
        XCTAssertEqual(
            summary,
            "Two things missing: house connection box photo, hot-water answer. One thing to check: the photo and your note disagree about hot water."
        )
    }

    func testGateSummaryTextReturnsAllClearWhenEmpty() {
        XCTAssertEqual(
            LeaveSiteGateBuilder.gateSummaryText(from: []),
            "Everything looks complete. Ready to send to the office."
        )
    }

    // MARK: - Planner Request Followups Ordering

    func testRequestFollowUpsSortFirstAndPreservePlannerPrefix() {
        let followUpDTOs = [
            FollowUpDTO(
                id: "missing-1",
                item_id: "i1",
                slot_id: "hak_photo",
                zone_id: "z1",
                kind: "photo",
                prompt_de: nil,
                prompt: "Take HAK photo",
                reason: nil,
                why_de: nil,
                priority: 2,
                answer_type: nil,
                choices: nil
            ),
            FollowUpDTO(
                id: "conflict-1",
                item_id: "i2",
                slot_id: "heating_notes",
                zone_id: "z2",
                kind: "confirm",
                prompt_de: nil,
                prompt: "Confirm hot water tank",
                reason: nil,
                why_de: nil,
                priority: 3,
                answer_type: nil,
                choices: ["150 L tank", "Instantaneous heater"]
            ),
            FollowUpDTO(
                id: "request-42",
                item_id: "i3",
                slot_id: "hak_photo",
                zone_id: "z1",
                kind: "photo",
                prompt_de: nil,
                prompt: "house connection box, cover open",
                reason: "Planner needs fuse size",
                why_de: nil,
                priority: 1,
                answer_type: nil,
                choices: nil
            ),
        ]

        let result = VerificationAdapter.mapVerificationResult(
            visitId: "v-req",
            followUps: followUpDTOs,
            flags: []
        )
        let ordered = LeaveSiteGateBuilder.orderedIssues(result.issues)
        XCTAssertEqual(ordered.first?.id, "request-42")
        XCTAssertTrue(ordered.first?.isPlannerRequest == true)
        XCTAssertEqual(
            LeaveSiteGateBuilder.plannerRequestDisplayText(prompt: ordered.first?.instruction ?? ""),
            "Planner needs: house connection box, cover open"
        )
        XCTAssertEqual(ordered.map(\.id), ["request-42", "followup-missing-1", "followup-conflict-1"])

        let conflict = ordered.first { $0.id == "followup-conflict-1" }
        XCTAssertEqual(conflict?.choices, ["150 L tank", "Instantaneous heater"])
    }

    // MARK: - Safe-to-Leave State From Queue Counts

    func testSafeToLeaveStateFromQueueCounts() {
        let emptyQueue = SyncQueueSnapshot(
            isOnline: true,
            pendingCount: 0,
            syncingCount: 0,
            failedCount: 0,
            uploadedCount: 5,
            lastSyncedAt: Date()
        )
        let safe = SafeToLeaveState.from(snapshot: emptyQueue)
        XCTAssertEqual(safe, .safeToLeave)
        XCTAssertTrue(safe.isSafeToLeave)
        XCTAssertEqual(safe.headline, "Everything sent to the office. Safe to leave.")

        let sendingQueue = SyncQueueSnapshot(
            isOnline: true,
            pendingCount: 2,
            syncingCount: 1,
            failedCount: 0,
            uploadedCount: 2,
            lastSyncedAt: nil
        )
        let sending = SafeToLeaveState.from(snapshot: sendingQueue)
        XCTAssertEqual(sending, .stillSending(count: 3))
        XCTAssertFalse(sending.isSafeToLeave)
        XCTAssertEqual(sending.headline, "3 photos still sending. Keep the app open.")

        let failedQueue = SyncQueueSnapshot(
            isOnline: true,
            pendingCount: 0,
            syncingCount: 0,
            failedCount: 1,
            uploadedCount: 2,
            lastSyncedAt: nil,
            lastFailureReason: "Check API token in Settings"
        )
        let failed = SafeToLeaveState.from(snapshot: failedQueue)
        XCTAssertEqual(failed, .uploadFailed(count: 1, reason: "Check API token in Settings"))
        XCTAssertFalse(failed.isSafeToLeave)
    }

    // MARK: - Post-Shot Decision (Retake vs Keep on 2nd Try)

    func testPostShotDecisionRequiresRetakeOnFirstTryAndAllowsKeepOnSecondTry() {
        let darkTry1 = PostShotQualityEvaluator.decide(sharpness: 120, meanLuma: 30, attempt: 1)
        XCTAssertFalse(darkTry1.passed)
        XCTAssertEqual(darkTry1.issue, .dark)
        XCTAssertEqual(darkTry1.message, "Photo is too dark. Turn on the flashlight and retake it.")
        XCTAssertEqual(darkTry1.coachingHint, .moreLight)
        XCTAssertEqual(darkTry1.primaryActionTitle, "Retake")
        XCTAssertFalse(darkTry1.canKeepAnyway)

        let darkTry2 = PostShotQualityEvaluator.decide(sharpness: 120, meanLuma: 30, attempt: 2)
        XCTAssertFalse(darkTry2.passed)
        XCTAssertEqual(darkTry2.primaryActionTitle, "Retake")
        XCTAssertTrue(darkTry2.canKeepAnyway)

        let blurryTry1 = PostShotQualityEvaluator.decide(sharpness: 25, meanLuma: 120, attempt: 1)
        XCTAssertFalse(blurryTry1.passed)
        XCTAssertEqual(blurryTry1.issue, .blurry)
        XCTAssertEqual(blurryTry1.coachingHint, .holdStill)
        XCTAssertFalse(blurryTry1.canKeepAnyway)

        let goodShot = PostShotQualityEvaluator.decide(sharpness: 140, meanLuma: 130, attempt: 1)
        XCTAssertTrue(goodShot.passed)
        XCTAssertNil(goodShot.issue)
        XCTAssertFalse(goodShot.canKeepAnyway)
    }

    func testCoachingHintsAreFixedSetOfFourPhrases() {
        XCTAssertEqual(
            CoachingHint.allCases.map(\.phrase),
            [
                "Step closer",
                "More light, tap the torch",
                "Hold still",
                "Whole cabinet in frame",
            ]
        )
    }

    // MARK: - Talk Read-Back & Recovery Copy

    func testTalkFeedbackReadBackAndRecoveryMessage() {
        XCTAssertEqual(
            TalkFeedbackFormatter.readBackLine(for: "Hot water by gas boiler. Tank is 150 liters."),
            "Got it: Hot water by gas boiler"
        )
        XCTAssertNil(TalkFeedbackFormatter.readBackLine(for: "   "))
        XCTAssertEqual(
            TalkFeedbackFormatter.recoveryMessage,
            "I didn't catch that. Say it again, or take a photo of the label."
        )
    }

    // MARK: - Safe-to-Leave Variant (honesty rules)

    private func queue(pending: Int = 0, syncing: Int = 0, failed: Int = 0, reason: String? = nil) -> SyncQueueSnapshot {
        SyncQueueSnapshot(
            isOnline: true,
            pendingCount: pending,
            syncingCount: syncing,
            failedCount: failed,
            uploadedCount: 4,
            lastSyncedAt: nil,
            lastFailureReason: reason
        )
    }

    func testSafeToLeaveVariantSuccessOnlyWhenQueueEmptyCapturedAndNothingOpen() {
        let v = SafeToLeaveResolver.variant(
            snapshot: queue(), capturedPhotoCount: 3, capturedNoteCount: 0, openItemCount: 0, leftAnyway: false
        )
        XCTAssertEqual(v, .safeToLeave)
        XCTAssertTrue(v.showsSuccess)
        XCTAssertEqual(v.headline, "Everything sent to the office. Safe to leave.")

        let notesOnly = SafeToLeaveResolver.variant(
            snapshot: queue(), capturedPhotoCount: 0, capturedNoteCount: 1, openItemCount: 0, leftAnyway: false
        )
        XCTAssertEqual(notesOnly, .safeToLeave)
    }

    func testSafeToLeaveVariantStillSendingShowsLiveCountWithoutSuccess() {
        let v = SafeToLeaveResolver.variant(
            snapshot: queue(pending: 2, syncing: 1), capturedPhotoCount: 5, capturedNoteCount: 0, openItemCount: 0, leftAnyway: false
        )
        XCTAssertEqual(v, .stillSending(count: 3))
        XCTAssertFalse(v.showsSuccess)
        XCTAssertEqual(v.headline, "3 photos still sending. Keep the app open.")
        XCTAssertNotEqual(v.systemImage, "checkmark.circle.fill")

        let one = SafeToLeaveResolver.variant(
            snapshot: queue(syncing: 1), capturedPhotoCount: 1, capturedNoteCount: 0, openItemCount: 2, leftAnyway: true
        )
        XCTAssertEqual(one.headline, "1 photo still sending. Keep the app open.")
    }

    func testSafeToLeaveVariantLeftAnywayWithOpenItemsIsNeutral() {
        let v = SafeToLeaveResolver.variant(
            snapshot: queue(), capturedPhotoCount: 3, capturedNoteCount: 1, openItemCount: 2, leftAnyway: true
        )
        XCTAssertEqual(v, .sentWithOpenItems(count: 2))
        XCTAssertFalse(v.showsSuccess)
        XCTAssertEqual(v.headline, "Sent to the office. 2 open items noted for the planner.")

        let singular = SafeToLeaveResolver.variant(
            snapshot: queue(), capturedPhotoCount: 1, capturedNoteCount: 0, openItemCount: 1, leftAnyway: true
        )
        XCTAssertEqual(singular.headline, "Sent to the office. 1 open item noted for the planner.")
    }

    func testSafeToLeaveVariantOpenItemsWithoutLeaveAnywayIsNotSuccess() {
        let v = SafeToLeaveResolver.variant(
            snapshot: queue(), capturedPhotoCount: 3, capturedNoteCount: 0, openItemCount: 1, leftAnyway: false
        )
        XCTAssertEqual(v, .openItemsRemain(count: 1))
        XCTAssertFalse(v.showsSuccess)
    }

    func testSafeToLeaveVariantNothingCapturedNeverShowsSuccess() {
        let v = SafeToLeaveResolver.variant(
            snapshot: queue(), capturedPhotoCount: 0, capturedNoteCount: 0, openItemCount: 0, leftAnyway: false
        )
        XCTAssertEqual(v, .nothingCaptured)
        XCTAssertFalse(v.showsSuccess)
        XCTAssertEqual(v.headline, "Nothing captured yet.")

        let leftAnyway = SafeToLeaveResolver.variant(
            snapshot: queue(), capturedPhotoCount: 0, capturedNoteCount: 0, openItemCount: 3, leftAnyway: true
        )
        XCTAssertEqual(leftAnyway, .nothingCaptured)
    }

    func testSafeToLeaveVariantFailedUploadWinsOverEverything() {
        let v = SafeToLeaveResolver.variant(
            snapshot: queue(pending: 1, failed: 2, reason: "No network"), capturedPhotoCount: 0, capturedNoteCount: 0, openItemCount: 0, leftAnyway: false
        )
        XCTAssertEqual(v, .uploadFailed(count: 2, reason: "No network"))
        XCTAssertFalse(v.showsSuccess)
    }

    // MARK: - Leave-Site Gate Rows

    private func issue(
        id: String,
        kind: VerificationIssueKind,
        severity: FlagSeverity = .warning,
        title: String,
        instruction: String = "Do the thing.",
        reason: String? = nil,
        choices: [String] = []
    ) -> VerificationIssue {
        VerificationIssue(
            id: id,
            kind: kind,
            severity: severity,
            title: title,
            instruction: instruction,
            reasonDetail: reason,
            slotId: "slot-\(id)",
            zoneId: nil,
            itemId: nil,
            photoId: nil,
            blocking: true,
            isResolved: false,
            choices: choices
        )
    }

    func testGateItemsAreSpecificWithToneAndSummaryLine() {
        let issues = [
            issue(id: "m1", kind: .retakePhoto, title: "Meter cabinet photo is blurry", reason: "Fuse ratings cannot be read."),
            issue(id: "m2", kind: .missingItem, title: "House connection box photo is missing", reason: "Needed to confirm grid amperage."),
            issue(id: "r1", kind: .riskFlag, severity: .critical, title: "Possible asbestos garage roof", reason: "1968 build year."),
            issue(
                id: "c1",
                kind: .conflict,
                title: "Hot water tank conflict",
                instruction: "The photo and your note disagree about hot water.",
                choices: ["150 L tank", "Instantaneous heater"]
            ),
        ]
        let items = GateItemBuilder.items(from: issues)
        XCTAssertEqual(items.count, 4)

        let meter = items.first { $0.id == "m1" }
        XCTAssertEqual(meter?.title, "Meter cabinet photo is blurry")
        XCTAssertEqual(meter?.reason, "Fuse ratings cannot be read")
        XCTAssertEqual(meter?.tone, .required)
        XCTAssertEqual(meter?.statusWord, "Missing")

        let hazard = items.first { $0.id == "r1" }
        XCTAssertEqual(hazard?.tone, .required)
        XCTAssertEqual(hazard?.statusWord, "Hazard")

        let conflict = items.first { $0.id == "c1" }
        XCTAssertEqual(conflict?.isConflict, true)
        XCTAssertEqual(conflict?.tone, .check)
        XCTAssertEqual(conflict?.choices, ["150 L tank", "Instantaneous heater"])
        XCTAssertEqual(conflict?.reason, "The photo and your note disagree about hot water")

        XCTAssertEqual(GateItemBuilder.summaryLine(for: items), "2 missing \u{00B7} 2 to check")
    }

    func testGateRequestRowIsNeutralAndSummaryMentionsPlanner() {
        let request = VerificationIssue(
            id: "request-7",
            kind: .missingItem,
            severity: .info,
            title: "Request",
            instruction: "house connection box, cover open",
            reasonDetail: nil,
            slotId: "hak_photo",
            zoneId: nil,
            itemId: nil,
            photoId: nil,
            blocking: true,
            isResolved: false
        )
        let items = GateItemBuilder.items(from: [request])
        XCTAssertEqual(items.first?.tone, .request)
        XCTAssertEqual(items.first?.title, "Planner needs: house connection box, cover open")
        XCTAssertEqual(GateItemBuilder.summaryLine(for: items), "1 from planner")
    }

    func testGateSummaryAndBottomActionWhenNothingRemains() {
        XCTAssertEqual(GateItemBuilder.summaryLine(for: []), "Nothing open")
        XCTAssertEqual(GateItemBuilder.bottomAction(itemCount: 0), .finishVisit)
        XCTAssertEqual(GateItemBuilder.bottomAction(itemCount: 2), .doFirstItem)
    }
}
