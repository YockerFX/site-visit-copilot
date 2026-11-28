import Foundation

final class OnDeviceVisionRouter: OnDeviceVisionService, @unchecked Sendable {
    private let preferenceProvider: @Sendable () -> OnDeviceAIEnginePreference
    private let gemmaEngine: OnDeviceVisionService
    private let appleVisionEngine: OnDeviceVisionService
    private let mockEngine: OnDeviceVisionService
    private let thermalStateProvider: @Sendable () -> ProcessInfo.ThermalState
    private let lowPowerModeProvider: @Sendable () -> Bool

    init(
        preferenceProvider: @escaping @Sendable () -> OnDeviceAIEnginePreference,
        gemmaEngine: OnDeviceVisionService = GemmaLiteRTVisionEngine(),
        appleVisionEngine: OnDeviceVisionService = AppleVisionOCREngine(),
        mockEngine: OnDeviceVisionService = MockOnDeviceVisionEngine(),
        thermalStateProvider: @escaping @Sendable () -> ProcessInfo.ThermalState = { ProcessInfo.processInfo.thermalState },
        lowPowerModeProvider: @escaping @Sendable () -> Bool = { ProcessInfo.processInfo.isLowPowerModeEnabled }
    ) {
        self.preferenceProvider = preferenceProvider
        self.gemmaEngine = gemmaEngine
        self.appleVisionEngine = appleVisionEngine
        self.mockEngine = mockEngine
        self.thermalStateProvider = thermalStateProvider
        self.lowPowerModeProvider = lowPowerModeProvider
    }

    private var shouldSkipGemmaForDeviceHealth: Bool {
        GemmaRuntimeGuard.shouldSkipGemmaForDeviceHealth(
            thermalState: thermalStateProvider(),
            isLowPowerModeEnabled: lowPowerModeProvider()
        )
    }

    private func resolvedEngine() -> OnDeviceVisionService {
        switch preferenceProvider() {
        case .mock:
            return mockEngine
        case .appleVisionOCR:
            return appleVisionEngine
        case .gemmaLiteRT:
            if !shouldSkipGemmaForDeviceHealth && gemmaEngine.isReady {
                return gemmaEngine
            }
            return appleVisionEngine
        case .auto:
            if !shouldSkipGemmaForDeviceHealth && gemmaEngine.isReady {
                return gemmaEngine
            }
            return appleVisionEngine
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
