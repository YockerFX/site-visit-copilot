import Foundation

actor MockVisitService: VisitRepository, ChecklistService, AuditSyncService {
    private let store: LocalStorageStore
    private var visits: [VisitSummary]
    private var briefs: [String: ObjectBrief]
    private var lastVerification: [String: VerificationResult] = [:]
    private var simulatedOffline = false

    init(store: LocalStorageStore = LocalStorageStore()) {
        self.store = store
        self.visits = Self.seededVisits()
        self.briefs = Self.seededBriefs()
    }

    func setSimulatedOffline(_ offline: Bool) {
        simulatedOffline = offline
    }

    func reset() async {
        visits = Self.seededVisits()
        briefs = Self.seededBriefs()
        lastVerification.removeAll()
    }

    // MARK: - VisitRepository

    func fetchVisits() async throws -> [VisitSummary] {
        visits
    }

    func fetchObjectBrief(visitId: String) async throws -> ObjectBrief {
        if let brief = briefs[visitId] {
            return brief
        }
        return ObjectBrief(
            visitId: visitId,
            objectSummary: nil,
            jobDescription: "Technical site assessment.",
            jobTypes: [.pv],
            buildingType: nil,
            constructionYear: nil,
            eraLabel: nil,
            collectedNotes: [],
            priorRiskHints: [],
            pinnedPhotos: [],
            isFirstTechnicalVisit: true
        )
    }

    func updateVisitStatus(visitId: String, status: VisitStatus) async {
        guard let idx = visits.firstIndex(where: { $0.id == visitId }) else { return }
        visits[idx].status = status
        if status == .submitted || status == .forcePassed {
            visits[idx].openFlagsCount = 0
        }
    }

    // MARK: - ChecklistService

    func fetchAndLockChecklist(for visit: VisitSummary) async throws -> AuditChecklist {
        if let persisted = await store.loadChecklist(visitId: visit.id) {
            return persisted
        }
        let generated = Self.buildChecklist(for: visit)
        try await store.saveChecklist(generated)
        return generated
    }

    func loadPersistedChecklist(visitId: String) async -> AuditChecklist? {
        await store.loadChecklist(visitId: visitId)
    }

    func saveChecklist(_ checklist: AuditChecklist) async throws {
        try await store.saveChecklist(checklist)
    }

    // MARK: - AuditSyncService

    func submitAudit(
        visitId: String,
        checklist: AuditChecklist,
        photos: [CapturedPhoto],
        audioNotes: [AudioNote],
        draftFacts: [OnDeviceDraftFact]
    ) async throws -> VerificationResult {
        if simulatedOffline {
            throw URLError(.notConnectedToInternet)
        }

        var issues: [VerificationIssue] = []

        if visitId == "demo-lindenweg" {
            let hakCaptured = checklist.allSlots.first { $0.id == "hak_photo" }?.status == .captured
            let roofCloseupCaptured = checklist.allSlots.first { $0.id == "roof_edge_closeup" }?.status == .captured
            let basementPhotos = photos.filter { $0.slotId == "meter_cabinet_open" }
            let hasSharpMeter = basementPhotos.contains { ($0.sharpnessScore ?? 100) >= 65 }

            if !hasSharpMeter {
                issues.append(
                    VerificationIssue(
                        id: "retake-meter-blurry",
                        kind: .retakePhoto,
                        severity: .warning,
                        title: basementPhotos.isEmpty ? "Meter cabinet photo is missing" : "Meter cabinet photo is blurry",
                        instruction: "Turn on torch and capture a sharp front photo of the open meter cabinet.",
                        reasonDetail: "Fuse ratings and free space cannot be read clearly.",
                        slotId: "meter_cabinet_open",
                        zoneId: "zone_electrical",
                        itemId: "meter_cabinet_open",
                        photoId: basementPhotos.first?.id,
                        blocking: true,
                        isResolved: false
                    )
                )
            }

            if !hakCaptured {
                issues.append(
                    VerificationIssue(
                        id: "missing-hak",
                        kind: .missingItem,
                        severity: .warning,
                        title: "House connection box (HAK) photo is missing",
                        instruction: "Capture the HAK box and main fuse rating near the basement entry.",
                        reasonDetail: "Required to confirm grid connection amperage (VDE-AR-N 4100).",
                        slotId: "hak_photo",
                        zoneId: "zone_electrical",
                        itemId: "hak_photo",
                        photoId: nil,
                        blocking: true,
                        isResolved: false
                    )
                )
            }

            if !roofCloseupCaptured {
                issues.append(
                    VerificationIssue(
                        id: "flag-asbestos-roof",
                        kind: .riskFlag,
                        severity: .critical,
                        title: "Possible asbestos garage roof",
                        instruction: "Capture a close-up of the corrugated roof edge before planning PV mounting.",
                        reasonDetail: "1968 build year with corrugated panels — PV mounting requires human clearance.",
                        slotId: "roof_edge_closeup",
                        zoneId: "zone_roof",
                        itemId: nil,
                        photoId: nil,
                        blocking: true,
                        isResolved: false
                    )
                )
            }

            issues.append(
                VerificationIssue(
                    id: "conflict-hot-water",
                    kind: .conflict,
                    severity: .warning,
                    title: "Hot water tank conflict",
                    instruction: "The photo and your note disagree about hot water.",
                    reasonDetail: "Prior intake note mentions instantaneous heater, but boiler room photo shows 150 L tank.",
                    slotId: "heating_notes",
                    zoneId: "zone_heating",
                    itemId: nil,
                    photoId: nil,
                    blocking: false,
                    isResolved: false,
                    priority: 3,
                    choices: ["150 L hot-water tank", "Instantaneous heater"]
                )
            )
        } else if visitId == "demo-sonnenallee" {
            let outdoorCaptured = checklist.allSlots.first { $0.id == "hp_outdoor" }?.status == .captured
            if !outdoorCaptured {
                issues.append(
                    VerificationIssue(
                        id: "missing-outdoor-hp",
                        kind: .missingItem,
                        severity: .warning,
                        title: "Outdoor unit location photo is missing",
                        instruction: "Take a photo of the proposed outdoor heat pump placement and clearance to neighbor.",
                        reasonDetail: "Required for noise distance check.",
                        slotId: "hp_outdoor",
                        zoneId: "zone_outdoor",
                        itemId: "hp_outdoor",
                        photoId: nil,
                        blocking: true,
                        isResolved: false
                    )
                )
            }
        } else {
            // demo-neubauweg passes cleanly once at least one required photo exists
            let missingRequired = checklist.requiredPhotoSlots.filter { $0.status == .pending }
            if photos.isEmpty && !missingRequired.isEmpty {
                issues.append(
                    VerificationIssue(
                        id: "missing-required-photo",
                        kind: .missingItem,
                        severity: .warning,
                        title: "Required site photos are missing",
                        instruction: "Capture at least the roof overview and meter cabinet before finishing.",
                        reasonDetail: nil,
                        slotId: missingRequired.first?.id,
                        zoneId: missingRequired.first?.zoneId,
                        itemId: nil,
                        photoId: nil,
                        blocking: true,
                        isResolved: false
                    )
                )
            }
        }

        let outcome: VerificationOutcome = issues.isEmpty ? .passed : .actionRequired
        let summary = issues.isEmpty
            ? "All checks passed — ready to send to office."
            : "\(issues.count) items need attention before leaving."

        let result = VerificationResult(
            visitId: visitId,
            checkedAt: Date(),
            outcome: outcome,
            summaryMessage: summary,
            issues: issues
        )
        lastVerification[visitId] = result
        return result
    }

    func fetchVerification(visitId: String) async throws -> VerificationResult {
        if let existing = lastVerification[visitId] {
            return existing
        }
        return VerificationResult(
            visitId: visitId,
            checkedAt: Date(),
            outcome: .passed,
            summaryMessage: "All checks passed — ready to send to office.",
            issues: []
        )
    }

    func completeVisit(visitId: String, forcePass: ForcePassRecord?) async throws {
        await updateVisitStatus(visitId: visitId, status: forcePass == nil ? .submitted : .forcePassed)
    }

    // MARK: - Seeded Data

    private static func seededVisits() -> [VisitSummary] {
        [
            VisitSummary(
                id: "demo-lindenweg",
                title: "Lindenweg 7",
                streetAddress: "Lindenweg 7",
                postalCode: "86150",
                city: "Augsburg",
                homeownerName: "Familie Weber",
                scheduledWindow: "09:30 – 11:00",
                isCurrentVisit: true,
                jobTypes: [.pv, .battery, .heatPump],
                jobDescription: "Full energy upgrade: 10 kWp roof PV, 10 kWh battery storage, and oil-to-heat-pump replacement.",
                status: .inProgress,
                checklistId: "cl-pv-battery-hp",
                openFlagsCount: 2,
                pendingUploadCount: 0
            ),
            VisitSummary(
                id: "demo-sonnenallee",
                title: "Sonnenallee 12",
                streetAddress: "Sonnenallee 12",
                postalCode: "80331",
                city: "Munich",
                homeownerName: "Herr Becker",
                scheduledWindow: "13:00 – 14:30",
                isCurrentVisit: false,
                jobTypes: [.heatPump],
                jobDescription: "First technical visit for air-to-water heat pump retrofit and outdoor unit siting.",
                status: .notStarted,
                checklistId: "cl-heatpump-first",
                openFlagsCount: 0,
                pendingUploadCount: 0
            ),
            VisitSummary(
                id: "demo-neubauweg",
                title: "Neubauweg 4",
                streetAddress: "Neubauweg 4",
                postalCode: "86159",
                city: "Augsburg",
                homeownerName: "Frau Klein",
                scheduledWindow: "15:30 – 16:30",
                isCurrentVisit: false,
                jobTypes: [.pv, .wallbox],
                jobDescription: "South-facing solar PV array and 11 kW garage wallbox installation.",
                status: .notStarted,
                checklistId: "cl-pv-wallbox",
                openFlagsCount: 0,
                pendingUploadCount: 0
            ),
        ]
    }

    private static func seededBriefs() -> [String: ObjectBrief] {
        [
            "demo-lindenweg": ObjectBrief(
                visitId: "demo-lindenweg",
                objectSummary: "Detached 1968 single-family house with steep tiled main roof and corrugated garage annex. Existing oil boiler in basement.",
                jobDescription: "Full energy upgrade: 10 kWp roof PV, 10 kWh battery storage, and oil-to-heat-pump replacement.",
                jobTypes: [.pv, .battery, .heatPump],
                buildingType: .singleFamily,
                constructionYear: 1968,
                eraLabel: "1960–1979",
                collectedNotes: [
                    "Homeowner says garage roof was built in 1974 with corrugated sheets.",
                    "Basement meter cabinet has never been modernized since construction.",
                    "Existing oil tank room could host the battery inverter and heat pump indoor unit."
                ],
                priorRiskHints: [
                    PriorRiskHint(
                        id: "hint-vde-4100",
                        title: "Meter cabinet likely needs full upgrade",
                        detail: "Pre-1990 electrical panel usually lacks SLS switch, APZ field, and surge protection.",
                        severity: .warning,
                        normReference: "VDE-AR-N 4100",
                        costDeltaLabel: "+€2,800–€4,500"
                    ),
                    PriorRiskHint(
                        id: "hint-asbestos",
                        title: "Check corrugated garage roof for asbestos",
                        detail: "Capture a sharp close-up of the roof edge before quoting PV modules on the garage.",
                        severity: .critical,
                        normReference: "TRGS 519",
                        costDeltaLabel: nil
                    ),
                ],
                pinnedPhotos: [],
                isFirstTechnicalVisit: false
            ),
            "demo-sonnenallee": ObjectBrief(
                visitId: "demo-sonnenallee",
                objectSummary: nil,
                jobDescription: "First technical visit for air-to-water heat pump retrofit and outdoor unit siting.",
                jobTypes: [.heatPump],
                buildingType: nil,
                constructionYear: nil,
                eraLabel: nil,
                collectedNotes: [],
                priorRiskHints: [],
                pinnedPhotos: [],
                isFirstTechnicalVisit: true
            ),
            "demo-neubauweg": ObjectBrief(
                visitId: "demo-neubauweg",
                objectSummary: "Modern 2021 single-family house with prepared empty conduit from roof to utility room.",
                jobDescription: "South-facing solar PV array and 11 kW garage wallbox installation.",
                jobTypes: [.pv, .wallbox],
                buildingType: .singleFamily,
                constructionYear: 2021,
                eraLabel: "Post-2010",
                collectedNotes: [
                    "Homeowner wants 11 kW wallbox mounted on left inner garage wall."
                ],
                priorRiskHints: [],
                pinnedPhotos: [],
                isFirstTechnicalVisit: false
            ),
        ]
    }

    private static func buildChecklist(for visit: VisitSummary) -> AuditChecklist {
        var zones: [ChecklistZone] = []

        if visit.jobTypes.contains(.pv) {
            zones.append(
                ChecklistZone(
                    id: "zone_roof",
                    title: "Roof & exterior",
                    order: 1,
                    slots: [
                        ChecklistSlot(
                            id: "roof_overview_1",
                            zoneId: "zone_roof",
                            title: "Main roof overview",
                            prompt: "Capture full south/west roof face showing chimneys, dormers, and shading.",
                            hint: "Step back so gutters and ridge are visible.",
                            kind: .photo,
                            required: true,
                            targetCategory: .roofOverview,
                            factKeys: ["roof.material"],
                            choices: [],
                            unit: nil,
                            status: .pending,
                            capturedPhotoIds: [],
                            textAnswer: nil,
                            selectedChoice: nil,
                            numericAnswer: nil,
                            skipReason: nil
                        ),
                        ChecklistSlot(
                            id: "roof_edge_closeup",
                            zoneId: "zone_roof",
                            title: "Roof edge & material close-up",
                            prompt: "Take a close-up of the roof tiles or corrugated sheets along the edge.",
                            hint: "Important for pre-1993 buildings to verify roof material.",
                            kind: .photo,
                            required: visit.id == "demo-lindenweg",
                            targetCategory: .roofCloseUp,
                            factKeys: ["roof.material"],
                            choices: [],
                            unit: nil,
                            status: .pending,
                            capturedPhotoIds: [],
                            textAnswer: nil,
                            selectedChoice: nil,
                            numericAnswer: nil,
                            skipReason: nil
                        ),
                        ChecklistSlot(
                            id: "roof_material_choice",
                            zoneId: "zone_roof",
                            title: "Roof covering material",
                            prompt: "Select the primary roof covering type.",
                            hint: nil,
                            kind: .choice,
                            required: true,
                            targetCategory: nil,
                            factKeys: ["roof.material"],
                            choices: ["Clay Tile", "Concrete Tile", "Metal", "Corrugated Cement", "Flat Bitumen"],
                            unit: nil,
                            status: .pending,
                            capturedPhotoIds: [],
                            textAnswer: nil,
                            selectedChoice: nil,
                            numericAnswer: nil,
                            skipReason: nil
                        ),
                    ]
                )
            )
        }

        zones.append(
            ChecklistZone(
                id: "zone_electrical",
                title: "Basement & electrical",
                order: 2,
                slots: [
                    ChecklistSlot(
                        id: "meter_cabinet_open",
                        zoneId: "zone_electrical",
                        title: "Meter cabinet (open)",
                        prompt: "Open the cabinet door and capture the full interior, meters, and top rail.",
                        hint: "Use torch in dark basements so fuse labels stay crisp.",
                        kind: .photo,
                        required: true,
                        targetCategory: .meterCabinet,
                        factKeys: ["meter_cabinet.age_class", "meter_cabinet.fuse_type", "meter_cabinet.free_space"],
                        choices: [],
                        unit: nil,
                        status: .pending,
                        capturedPhotoIds: [],
                        textAnswer: nil,
                        selectedChoice: nil,
                        numericAnswer: nil,
                        skipReason: nil
                    ),
                    ChecklistSlot(
                        id: "main_fuse_label",
                        zoneId: "zone_electrical",
                        title: "Main fuse rating label",
                        prompt: "Capture a sharp close-up of the SLS / NH main fuse amperage rating.",
                        hint: "Hold steady until label text (for example 35A or 63A) is clear.",
                        kind: .photo,
                        required: true,
                        targetCategory: .mainFuseLabel,
                        factKeys: ["house_connection.main_fuse_a"],
                        choices: [],
                        unit: nil,
                        status: .pending,
                        capturedPhotoIds: [],
                        textAnswer: nil,
                        selectedChoice: nil,
                        numericAnswer: nil,
                        skipReason: nil
                    ),
                    ChecklistSlot(
                        id: "hak_photo",
                        zoneId: "zone_electrical",
                        title: "House connection box (HAK)",
                        prompt: "Capture the sealed house connection box on the cellar wall.",
                        hint: nil,
                        kind: .photo,
                        required: true,
                        targetCategory: .houseConnectionBox,
                        factKeys: ["house_connection.main_fuse_a"],
                        choices: [],
                        unit: nil,
                        status: .pending,
                        capturedPhotoIds: [],
                        textAnswer: nil,
                        selectedChoice: nil,
                        numericAnswer: nil,
                        skipReason: nil
                    ),
                    ChecklistSlot(
                        id: "cable_route_meters",
                        zoneId: "zone_electrical",
                        title: "Estimated cable route length",
                        prompt: "Enter estimated distance from meter cabinet to inverter or wallbox.",
                        hint: nil,
                        kind: .number,
                        required: false,
                        targetCategory: nil,
                        factKeys: ["electrical.cable_route_m"],
                        choices: [],
                        unit: "m",
                        status: .pending,
                        capturedPhotoIds: [],
                        textAnswer: nil,
                        selectedChoice: nil,
                        numericAnswer: nil,
                        skipReason: nil
                    ),
                ]
            )
        )

        if visit.jobTypes.contains(.heatPump) {
            zones.append(
                ChecklistZone(
                    id: "zone_heating",
                    title: "Heating & hot water",
                    order: 3,
                    slots: [
                        ChecklistSlot(
                            id: "heating_room_overview",
                            zoneId: "zone_heating",
                            title: "Heating system & boiler room",
                            prompt: "Capture the existing boiler, piping, hot water tank, or mechanical heating room.",
                            hint: nil,
                            kind: .photo,
                            required: true,
                            targetCategory: .heatingSystem,
                            factKeys: ["heating.type"],
                            choices: [],
                            unit: nil,
                            status: .pending,
                            capturedPhotoIds: [],
                            textAnswer: nil,
                            selectedChoice: nil,
                            numericAnswer: nil,
                            skipReason: nil
                        ),
                        ChecklistSlot(
                            id: "heater_nameplate",
                            zoneId: "zone_heating",
                            title: "Existing heater nameplate",
                            prompt: "Capture the brand, model, kW rating, and construction year plate.",
                            hint: nil,
                            kind: .photo,
                            required: true,
                            targetCategory: .heaterNameplate,
                            factKeys: ["heating.type"],
                            choices: [],
                            unit: nil,
                            status: .pending,
                            capturedPhotoIds: [],
                            textAnswer: nil,
                            selectedChoice: nil,
                            numericAnswer: nil,
                            skipReason: nil
                        ),
                        ChecklistSlot(
                            id: "heating_notes",
                            zoneId: "zone_heating",
                            title: "Heating room & hot water notes",
                            prompt: "Note hot water tank volume, radiator types, or pipe access.",
                            hint: nil,
                            kind: .freetext,
                            required: false,
                            targetCategory: nil,
                            factKeys: ["heating.notes"],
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
                )
            )
            zones.append(
                ChecklistZone(
                    id: "zone_outdoor",
                    title: "Outdoor unit placement",
                    order: 4,
                    slots: [
                        ChecklistSlot(
                            id: "hp_outdoor",
                            zoneId: "zone_outdoor",
                            title: "Proposed outdoor unit spot",
                            prompt: "Capture the planned heat pump outdoor spot and clearance to property line.",
                            hint: "Include wall penetration path and ground surface.",
                            kind: .photo,
                            required: true,
                            targetCategory: .outdoorUnitLocation,
                            factKeys: ["heat_pump.outdoor_location"],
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
                )
            )
        }

        let templateName = visit.jobTypes.map(\.displayName).joined(separator: " + ") + " Technical Visit"
        return AuditChecklist(
            id: visit.checklistId,
            visitId: visit.id,
            jobTypes: visit.jobTypes,
            templateName: templateName,
            fetchedAt: Date(),
            zones: zones
        )
    }
}
