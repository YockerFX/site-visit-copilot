import XCTest

/// Finish -> review -> force pass / standard finish -> submitted -> home, against the mock
/// verifier. With only the roof overview captured, demo-lindenweg returns four issues:
/// blurry/missing meter cabinet (retake), missing HAK (missing), asbestos roof (risk) and
/// the hot-water conflict (risk, non-blocking).
final class ReviewUITests: SiteVisitUITestCase {
    private func reviewWithOnePhoto() {
        startCurrentVisitCapture()
        shootGuidedPhoto()
        finishVisitFromGuidedCapture()
    }

    func testFinishVisitShowsIssueBuckets() {
        reviewWithOnePhoto()
        waitForLabel(element("review.outcome"), contains: "4 items need attention before leaving")
        XCTAssertEqual(element("review.counts").label, "1 photos • 0 voice notes captured")
        XCTAssertTrue(app.staticTexts["Photos to Retake"].exists)
        XCTAssertTrue(app.staticTexts["Missing Photos and Details"].exists)
        scrollIntoView(app.staticTexts["Risk Flags and Conflicts"])
        XCTAssertTrue(app.staticTexts["Risk Flags and Conflicts"].exists)
        XCTAssertTrue(app.staticTexts["Possible asbestos garage roof"].exists)
        XCTAssertTrue(button("review.checkAgain").exists)
        XCTAssertTrue(button("review.finishAnyway").exists)
        XCTAssertFalse(app.tabBars.firstMatch.isHittable)
        attachScreenshot(named: "review")
    }

    func testCheckAgainRerunsVerification() {
        reviewWithOnePhoto()
        tap("review.checkAgain")
        waitForLabel(element("review.outcome"), contains: "4 items need attention")
        XCTAssertTrue(button("review.checkAgain").exists)
    }

    func testConfirmOnSiteResolvesConflict() {
        reviewWithOnePhoto()
        let resolve = element("review.issue.conflict-hot-water.resolve")
        reveal(resolve, above: button("review.checkAgain"))
        resolve.tap()
        waitForDisappearance(resolve)
        waitForLabel(element("review.outcome"), contains: "3 items need attention")
    }

    func testRetakeOpensCameraForTheRightSlot() {
        reviewWithOnePhoto()
        tap("review.issue.retake-meter-blurry.action")
        let cameraNav = app.navigationBars["Meter Cabinet (Open)"]
        waitFor(cameraNav)
        tap("Capture Photo")
        tap("Use Photo")
        waitForDisappearance(cameraNav)
        waitFor(element("capture.shutter"))

        finishVisitFromGuidedCapture()
        waitForLabel(element("review.counts"), contains: "2 photos")
        XCTAssertFalse(element("review.issue.retake-meter-blurry.action").exists, "Meter retake resolved by the new photo")
    }

    func testCaptureNowOpensCameraForMissingHak() {
        reviewWithOnePhoto()
        let captureNow = element("review.issue.missing-hak.action")
        reveal(captureNow, above: button("review.checkAgain"))
        captureNow.tap()
        let cameraNav = app.navigationBars["House Connection Box (HAK)"]
        waitFor(cameraNav)
        cameraNav.buttons["Close"].tap()
        waitForDisappearance(cameraNav)
        waitFor(element("capture.shutter"))
    }

    func testForcePassSheetRequiresConfirmationAndNoteForOther() {
        reviewWithOnePhoto()
        tap("review.finishAnyway")
        let confirm = waitFor(button("forcePass.confirm"))
        XCTAssertFalse(confirm.isEnabled, "Cannot confirm before ticking the confirmation")
        attachScreenshot(named: "force-pass")

        tap("forcePass.reason.other")
        XCTAssertTrue(button("forcePass.reason.other").isSelected)
        toggleOn(element("forcePass.confirmToggle"), above: confirm)
        XCTAssertFalse(confirm.isEnabled, "Reason 'Other' needs a note")

        let note = element("forcePass.note")
        reveal(note, above: confirm)
        note.tap()
        note.typeText("Garage locked, homeowner sends photo")
        waitForEnabled(confirm)

        tap("forcePass.back")
        waitForDisappearance(confirm)
        XCTAssertTrue(button("review.finishAnyway").exists)
    }

    func testForcePassSubmitsAndHomeShowsUpdatedVisit() {
        reviewWithOnePhoto()
        tap("review.finishAnyway")
        waitFor(button("forcePass.confirm"))
        tap("forcePass.reason.area_inaccessible")
        toggleOn(element("forcePass.confirmToggle"), above: button("forcePass.confirm"))
        waitForEnabled(button("forcePass.confirm"))
        tap("forcePass.confirm")

        let title = waitFor(element("submitted.title"))
        XCTAssertEqual(title.label, "Audit Sent with Field Exception")
        XCTAssertTrue(app.staticTexts["FIELD EXCEPTION RECORD"].exists)
        attachScreenshot(named: "submitted-force-pass")

        tap("submitted.backHome")
        waitFor(element("home.greeting"))
        XCTAssertFalse(app.staticTexts["2 things to check"].exists, "Flags cleared after submission")
        XCTAssertTrue(app.tabBars.buttons["Home"].isHittable)

        selectTab("Schedule")
        let row = waitFor(element("schedule.visit.demo-lindenweg"))
        XCTAssertTrue(row.staticTexts["Force Passed"].waitForExistence(timeout: timeout))
    }

    func testStandardFinishAfterAllPhotos() {
        startCurrentVisitCapture()
        for _ in 0..<8 {
            if element("zoneCheck.title").exists {
                tap("zoneCheck.continue")
                waitForDisappearance(element("zoneCheck.title"))
            }
            if element("capture.allDone").exists { break }
            shootGuidedPhoto()
        }
        if element("zoneCheck.title").exists {
            tap("zoneCheck.continue")
        }
        waitFor(element("capture.allDone"))
        attachScreenshot(named: "all-photos-done")
        finishVisitFromGuidedCapture()

        waitForLabel(element("review.outcome"), contains: "1 items need attention")
        XCTAssertEqual(element("review.counts").label, "8 photos • 0 voice notes captured")
        tap("review.finishSend")

        let title = waitFor(element("submitted.title"))
        XCTAssertEqual(title.label, "Audit Sent to Office")
        tap("submitted.backHome")
        waitFor(element("home.greeting"))

        selectTab("Schedule")
        let row = waitFor(element("schedule.visit.demo-lindenweg"))
        XCTAssertTrue(row.staticTexts["Submitted"].waitForExistence(timeout: timeout))
    }
}
