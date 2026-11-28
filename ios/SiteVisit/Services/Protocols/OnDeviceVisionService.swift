import Foundation

protocol OnDeviceVisionService: Sendable {
    var engineName: String { get }
    var isReady: Bool { get }
    func prepare() async throws
    func analyze(jpegData: Data, activeChecklist: AuditChecklist) async throws -> VisionRecognitionResult
}
