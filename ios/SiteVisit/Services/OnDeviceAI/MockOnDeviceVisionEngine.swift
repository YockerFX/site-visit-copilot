import Foundation

/// Minimal deterministic stub for Simulator builds and unit tests.
final class MockOnDeviceVisionEngine: OnDeviceVisionService, @unchecked Sendable {
    let engineName = "Mock Detector (Stub)"
    var isReady: Bool { true }

    private let fixedResult: VisionRecognitionResult?

    init(fixedResult: VisionRecognitionResult? = nil) {
        self.fixedResult = fixedResult
    }

    func prepare() async throws {}

    func analyze(jpegData: Data, activeChecklist: AuditChecklist) async throws -> VisionRecognitionResult {
        if let fixedResult {
            return fixedResult
        }

        let nextCategory = activeChecklist.allSlots.first {
            $0.kind == .photo && ($0.status == .pending || $0.status == .retakeNeeded)
        }?.targetCategory ?? .meterCabinet

        return VisionRecognitionResult(
            category: nextCategory,
            confidence: 0.90,
            draftFacts: [],
            readableText: ["SIM-STUB"],
            latencyMilliseconds: 25,
            engineName: engineName
        )
    }
}
