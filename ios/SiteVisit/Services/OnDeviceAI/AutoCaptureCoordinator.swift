import Foundation

enum AutoCaptureEvent: Sendable {
    case coachStateChanged(state: CaptureState, phrase: String?)
    case debugStatus(String)
    case captured(
        jpegData: Data,
        slotId: String?,
        subjectLabel: String?,
        category: EquipmentCategory,
        sharpness: Double,
        draftFacts: [OnDeviceDraftFact]
    )
    case triggerAlert(LocalTriggerAlert)
}

/// Connects Stage 1 (CaptureCoach + SharpFrameBuffer) with Stage 2 (OnDeviceVisionService)
/// and deterministic local TriggerRuleEvaluator.
final class AutoCaptureCoordinator: @unchecked Sendable {
    private let visionService: OnDeviceVisionService
    private let coach: CaptureCoach
    private let frameBuffer: SharpFrameBuffer<Data>
    private let ruleEvaluator: TriggerRuleEvaluator
    private let cooldownSeconds: TimeInterval
    private let minimumConfidence: Double

    private let lock = NSLock()
    private var autoSnapEnabled = true
    private var isVisionBusy = false
    private var lastCaptureByKey: [String: TimeInterval] = [:]
    private var accumulatedFacts: [String: String] = [:]
    private var activeChecklist: AuditChecklist

    var onEvent: (@Sendable (AutoCaptureEvent) -> Void)?

    init(
        checklist: AuditChecklist,
        visionService: OnDeviceVisionService,
        coach: CaptureCoach = CaptureCoach(),
        frameBuffer: SharpFrameBuffer<Data> = SharpFrameBuffer<Data>(window: 0.8),
        ruleEvaluator: TriggerRuleEvaluator = TriggerRuleEvaluator(),
        cooldownSeconds: TimeInterval = 6.0,
        minimumConfidence: Double = 0.60,
        seedFacts: [String: String] = [:]
    ) {
        self.activeChecklist = checklist
        self.visionService = visionService
        self.coach = coach
        self.frameBuffer = frameBuffer
        self.ruleEvaluator = ruleEvaluator
        self.cooldownSeconds = cooldownSeconds
        self.minimumConfidence = minimumConfidence
        self.accumulatedFacts = seedFacts

        self.coach.onUpdate = { [weak self] update in
            self?.onEvent?(.coachStateChanged(state: update.state, phrase: update.phrase))
        }
    }

    func start(at now: TimeInterval? = nil) {
        lock.withLock {
            frameBuffer.reset()
            _ = coach.start(at: now)
        }
    }

    func stop(at now: TimeInterval? = nil) {
        lock.withLock {
            frameBuffer.reset()
            _ = coach.stop(at: now)
        }
    }

    func updateChecklist(_ checklist: AuditChecklist) {
        lock.withLock {
            activeChecklist = checklist
        }
    }

    func setAutoSnapEnabled(_ enabled: Bool) {
        lock.withLock {
            autoSnapEnabled = enabled
        }
    }

    func noteFrameArrived(at timestamp: TimeInterval) {
        lock.withLock {
            _ = coach.noteFrameArrived(at: timestamp)
        }
    }

    func tick(at timestamp: TimeInterval) {
        lock.withLock {
            _ = coach.tick(at: timestamp)
        }
    }

    func ingestEvaluatedFrame(jpegData: Data, sharpness: Double, motion: Double?, at timestamp: TimeInterval) {
        let stateInfo: (candidate: (jpeg: Data, score: Double, checklist: AuditChecklist)?, coachState: CaptureState, busy: Bool, enabled: Bool) = lock.withLock {
            frameBuffer.add(jpegData, score: sharpness, at: timestamp)
            _ = coach.ingest(score: sharpness, motion: motion, at: timestamp)

            let currentState = coach.state
            guard autoSnapEnabled, !isVisionBusy else {
                return (nil, currentState, isVisionBusy, autoSnapEnabled)
            }
            guard currentState == .sharp || currentState == .saved else {
                return (nil, currentState, false, true)
            }
            guard let best = frameBuffer.best(at: timestamp) else {
                return (nil, currentState, false, true)
            }

            isVisionBusy = true
            return ((best.payload, best.score, activeChecklist), currentState, false, true)
        }

        let motText = motion.map { String(format: "%.1f", $0) } ?? "-"
        let sharpText = String(format: "%.0f", sharpness)

        guard let candidate = stateInfo.candidate else {
            let reason = !stateInfo.enabled ? "paused" : (stateInfo.busy ? "AI busy" : "waiting(\(stateInfo.coachState.rawValue))")
            let msg = "sharp=\(sharpText) mot=\(motText) coach=\(stateInfo.coachState.rawValue) [\(reason)]"
            DebugLog.log("Coordinator", msg)
            onEvent?(.debugStatus(msg))
            return
        }

        let engineName = visionService.engineName
        let startMsg = "sharp=\(sharpText) mot=\(motText) -> running \(engineName)..."
        DebugLog.log("Coordinator", startMsg)
        onEvent?(.debugStatus(startMsg))

        Task.detached(priority: .userInitiated) { [weak self] in
            guard let self else { return }
            do {
                let result = try await self.visionService.analyze(
                    jpegData: candidate.jpeg,
                    activeChecklist: candidate.checklist
                )
                self.handleVisionResult(
                    result,
                    jpegData: candidate.jpeg,
                    sharpness: candidate.score,
                    at: timestamp
                )
            } catch {
                DebugLog.log("Coordinator", "Vision ERROR: \(error.localizedDescription)")
                self.onEvent?(.debugStatus("AI error: \(error.localizedDescription)"))
                self.handleVisionResult(
                    nil,
                    jpegData: candidate.jpeg,
                    sharpness: candidate.score,
                    at: timestamp
                )
            }
        }
    }

    /// Synchronous helper for deterministic unit testing without unstructured Task timing races.
    func evaluateCandidateNow(
        jpegData: Data,
        sharpness: Double,
        at timestamp: TimeInterval
    ) async -> Bool {
        let checklist = lock.withLock { activeChecklist }
        let enabled = lock.withLock { autoSnapEnabled }
        guard enabled else { return false }

        let result = try? await visionService.analyze(jpegData: jpegData, activeChecklist: checklist)
        return handleVisionResult(result, jpegData: jpegData, sharpness: sharpness, at: timestamp)
    }

    @discardableResult
    private func handleVisionResult(
        _ result: VisionRecognitionResult?,
        jpegData: Data,
        sharpness: Double,
        at timestamp: TimeInterval
    ) -> Bool {
        enum Decision {
            case ignore(String)
            case capture(slotId: String?, subjectLabel: String?, category: EquipmentCategory, facts: [OnDeviceDraftFact], alerts: [LocalTriggerAlert], summary: String)
        }

        let decision: Decision = lock.withLock {
            defer { isVisionBusy = false }
            func resetCoachIfSaved() {
                if coach.state == .saved {
                    frameBuffer.reset()
                    _ = coach.start(at: timestamp)
                }
            }
            guard autoSnapEnabled else {
                resetCoachIfSaved()
                return .ignore("autoSnap off")
            }
            guard let result else {
                resetCoachIfSaved()
                return .ignore("nil result")
            }

            let matchLabel = result.matchedSlotId ?? result.dynamicSubject ?? result.category.rawValue
            let baseSummary = "\(result.engineName): \(matchLabel) (\(String(format: "%.2f", result.confidence)), \(result.latencyMilliseconds)ms)"

            guard result.matchedSlotId != nil || result.isSiteEvidence || result.category != .other else {
                resetCoachIfSaved()
                return .ignore("\(baseSummary) -> ignored (not site evidence)")
            }
            guard result.confidence >= minimumConfidence else {
                resetCoachIfSaved()
                return .ignore("\(baseSummary) -> ignored (conf < \(minimumConfidence))")
            }

            let isSilentOCR = result.engineName.hasPrefix(AppleVisionOCREngine.displayName)

            let pendingPhotoSlots = activeChecklist.allSlots.filter {
                $0.kind == .photo && ($0.status == .pending || $0.status == .retakeNeeded)
            }

            let matchingSlot: ChecklistSlot?
            if isSilentOCR {
                matchingSlot = nil
            } else if let requestedSlotId = result.matchedSlotId {
                matchingSlot = pendingPhotoSlots.first { $0.id == requestedSlotId }
            } else if result.category != .other {
                matchingSlot = pendingPhotoSlots.first { $0.targetCategory == result.category }
            } else {
                matchingSlot = nil
            }

            // If no pending checklist slot matches AND vision did not mark it as site evidence, ignore.
            if !isSilentOCR && matchingSlot == nil && !result.isSiteEvidence {
                let pendingIds = pendingPhotoSlots.map(\.id).joined(separator: ",")
                resetCoachIfSaved()
                return .ignore("\(baseSummary) -> no pending slot (need: \(pendingIds))")
            }

            let normalizedSubject = (result.dynamicSubject ?? "site_evidence")
                .lowercased()
                .components(separatedBy: CharacterSet.alphanumerics.inverted)
                .filter { !$0.isEmpty }
                .prefix(3)
                .joined(separator: "_")
            let cooldownKey = matchingSlot?.id ?? (result.category != .other ? result.category.rawValue : "dyn_\(normalizedSubject)")

            if let last = lastCaptureByKey[cooldownKey], timestamp - last < cooldownSeconds {
                let remaining = cooldownSeconds - (timestamp - last)
                resetCoachIfSaved()
                return .ignore("\(baseSummary) -> cooldown \(String(format: "%.1f", remaining))s")
            }

            lastCaptureByKey[cooldownKey] = timestamp

            for fact in result.draftFacts {
                accumulatedFacts[fact.key] = fact.value
            }
            let alerts = ruleEvaluator.evaluate(facts: accumulatedFacts)
            frameBuffer.reset()
            _ = coach.start(at: timestamp)

            let resolvedCategory: EquipmentCategory = isSilentOCR ? .other : (matchingSlot?.targetCategory ?? result.category)
            let label: String? = isSilentOCR
                ? nil
                : (result.dynamicSubject ?? result.summary ?? matchingSlot?.title ?? (resolvedCategory != .other ? resolvedCategory.displayName : nil))
            let targetDesc = matchingSlot.map { "slot \($0.id)" } ?? (label.map { "dynamic evidence (\($0))" } ?? "backend evidence")

            return .capture(
                slotId: matchingSlot?.id,
                subjectLabel: label,
                category: resolvedCategory,
                facts: result.draftFacts,
                alerts: alerts,
                summary: "\(baseSummary) -> CAPTURED \(targetDesc)"
            )
        }

        switch decision {
        case .ignore(let reason):
            DebugLog.log("Coordinator", reason)
            onEvent?(.debugStatus(reason))
            return false
        case .capture(let slotId, let subjectLabel, let category, let facts, let alerts, let summary):
            DebugLog.log("Coordinator", summary)
            onEvent?(.debugStatus(summary))
            onEvent?(.captured(
                jpegData: jpegData,
                slotId: slotId,
                subjectLabel: subjectLabel,
                category: category,
                sharpness: sharpness,
                draftFacts: facts
            ))
            for alert in alerts {
                onEvent?(.triggerAlert(alert))
            }
            return true
        }
    }
}
