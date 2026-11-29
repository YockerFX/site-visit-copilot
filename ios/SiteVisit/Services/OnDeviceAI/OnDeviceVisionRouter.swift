import Foundation

final class DisabledOnDeviceVisionEngine: OnDeviceVisionService, @unchecked Sendable {
    let engineName = "Off (Backend Vision)"
    let isReady = false

    func prepare() async throws {}

    func analyze(jpegData: Data, activeChecklist: AuditChecklist) async throws -> VisionRecognitionResult {
        .empty(engineName: engineName, latencyMilliseconds: 0)
    }
}

final class OnDeviceVisionRouter: OnDeviceVisionService, @unchecked Sendable {
    private let preferenceProvider: @Sendable () -> OnDeviceAIEnginePreference
    private let disabledEngine: OnDeviceVisionService = DisabledOnDeviceVisionEngine()
    private let gemmaEngine: OnDeviceVisionService
    private let appleVisionEngine: OnDeviceVisionService
    private let mockEngine: OnDeviceVisionService

    init(
        preferenceProvider: @escaping @Sendable () -> OnDeviceAIEnginePreference,
        gemmaEngine: OnDeviceVisionService = GemmaLiteRTVisionEngine(),
        appleVisionEngine: OnDeviceVisionService = AppleVisionOCREngine(),
        mockEngine: OnDeviceVisionService = MockOnDeviceVisionEngine()
    ) {
        self.preferenceProvider = preferenceProvider
        self.gemmaEngine = gemmaEngine
        self.appleVisionEngine = appleVisionEngine
        self.mockEngine = mockEngine
    }

    private func resolvedEngine() -> OnDeviceVisionService {
        switch preferenceProvider() {
        case .off:
            return disabledEngine
        case .mock:
            return mockEngine
        case .appleVisionOCR:
            #if targetEnvironment(simulator)
            return mockEngine
            #else
            return appleVisionEngine
            #endif
        case .gemmaLiteRT:
            if gemmaEngine.isReady {
                return gemmaEngine
            }
            #if targetEnvironment(simulator)
            return mockEngine
            #else
            return appleVisionEngine
            #endif
        case .auto:
            #if targetEnvironment(simulator)
            return mockEngine
            #else
            return gemmaEngine.isReady ? gemmaEngine : appleVisionEngine
            #endif
        }
    }

    var engineName: String { resolvedEngine().engineName }
    var isReady: Bool { resolvedEngine().isReady }

    func prepare() async throws {
        try await resolvedEngine().prepare()
    }

    func analyze(jpegData: Data, activeChecklist: AuditChecklist) async throws -> VisionRecognitionResult {
        try await resolvedEngine().analyze(jpegData: jpegData, activeChecklist: activeChecklist)
    }
}
