import Foundation
import Vision
import ImageIO

enum EquipmentTextClassifier {
    struct ClassificationOutput: Equatable, Sendable {
        let category: EquipmentCategory
        let confidence: Double
        let draftFacts: [OnDeviceDraftFact]
    }

    static func classify(
        ocrLines: [String],
        imageLabels: [(identifier: String, confidence: Float)] = []
    ) -> ClassificationOutput {
        let joined = ocrLines.joined(separator: " ").lowercased()
        var facts: [OnDeviceDraftFact] = []
        var category: EquipmentCategory = .other
        var confidence: Double = 0.0

        // 1. Main fuse / HAK detection
        let hasHAKSignal = containsAny(joined, terms: ["hak", "hausanschluss", "nh00", "nh0", "sicherung"])
        if let ampMatch = firstCapture(
            in: joined,
            pattern: #"\b(35|50|63|80|100|125)\s?a\b"#
        ), hasHAKSignal {
            category = .mainFuseLabel
            confidence = 0.88
            facts.append(
                OnDeviceDraftFact(
                    key: "house_connection.main_fuse_a",
                    value: ampMatch,
                    confidence: 0.85,
                    readableText: ocrLines
                )
            )
            facts.append(
                OnDeviceDraftFact(
                    key: "house_connection.main_fuse_label_captured",
                    value: "true",
                    confidence: 0.88,
                    readableText: ocrLines
                )
            )
        } else if containsAny(joined, terms: ["hak", "hausanschlusskasten", "hausanschluss"]) {
            category = .houseConnectionBox
            confidence = 0.78
            facts.append(
                OnDeviceDraftFact(
                    key: "house_connection.main_fuse_label_captured",
                    value: "true",
                    confidence: 0.75,
                    readableText: ocrLines
                )
            )
        }

        // 2. Meter cabinet + fuse type + age class
        let hasScrewFuse = containsAny(joined, terms: ["neozed", "d02", "diazed", "d01", "schmelzeinsatz"])
        let hasBreakerFuse = containsAny(joined, terms: ["ls-schalter", "b16", "c16", "b25", "sls", "selektiv", "leitungsschutz"])
        let hasMeterKeyword = containsAny(joined, terms: ["zähler", "zaehler", "kwh", "ferraris", "eht", "vde 0603", "meter", "zählerschrank"])

        if hasScrewFuse || hasBreakerFuse || hasMeterKeyword {
            if category == .other {
                category = .meterCabinet
                confidence = max(confidence, (hasScrewFuse || hasBreakerFuse) ? 0.86 : 0.76)
            }
            if hasScrewFuse {
                facts.append(
                    OnDeviceDraftFact(
                        key: "meter_cabinet.fuse_type",
                        value: "screw",
                        confidence: 0.84,
                        readableText: ocrLines
                    )
                )
            } else if hasBreakerFuse {
                facts.append(
                    OnDeviceDraftFact(
                        key: "meter_cabinet.fuse_type",
                        value: "breaker",
                        confidence: 0.84,
                        readableText: ocrLines
                    )
                )
            }

            if let yearString = firstCapture(in: joined, pattern: #"\b(19[5-9]\d|20[0-2]\d)\b"#),
               let year = Int(yearString) {
                let ageClass: String
                if year < 1990 {
                    ageClass = "pre_1990"
                } else if year <= 2010 {
                    ageClass = "1990_2010"
                } else {
                    ageClass = "post_2010"
                }
                facts.append(
                    OnDeviceDraftFact(
                        key: "meter_cabinet.age_class",
                        value: ageClass,
                        confidence: 0.78,
                        readableText: ocrLines
                    )
                )
            }
        }

        // 3. Heat pump detection
        if containsAny(joined, terms: ["wärmepumpe", "waermepumpe", "heat pump", "r290", "r32", "cop"]) {
            if category == .other {
                category = .heatPump
                confidence = 0.85
            }
            facts.append(
                OnDeviceDraftFact(
                    key: "heating.type",
                    value: "heat_pump",
                    confidence: 0.84,
                    readableText: ocrLines
                )
            )
        }

        // 4. Heater nameplate / heating system
        let hasHeaterKeyword = containsAny(
            joined,
            terms: ["vaillant", "viessmann", "buderus", "wolf", "stiebel", "daikin", "bosch", "typ", "nennleistung", "baujahr"]
        )
        let hasKwRating = firstCapture(in: joined, pattern: #"\b(\d{1,2})\s?kw\b"#) != nil
        if hasHeaterKeyword || hasKwRating {
            if category == .other {
                category = .heaterNameplate
                confidence = (hasHeaterKeyword && hasKwRating) ? 0.87 : 0.76
            }
            if !facts.contains(where: { $0.key == "heating.type" }) {
                if containsAny(joined, terms: ["gas", "erdgas", "brennwert", "atmotec", "ecotec", "vitodens"]) {
                    facts.append(OnDeviceDraftFact(key: "heating.type", value: "gas", confidence: 0.76, readableText: ocrLines))
                } else if containsAny(joined, terms: ["öl", "oel", "heizöl", "vitola"]) {
                    facts.append(OnDeviceDraftFact(key: "heating.type", value: "oil", confidence: 0.76, readableText: ocrLines))
                }
            }
        }

        // 5. Roof visual classifier fallback
        if category == .other {
            let roofKeywords = ["roof", "shingle", "tile", "chimney", "gable"]
            if let bestRoof = imageLabels.first(where: { label in
                label.confidence >= 0.55 && roofKeywords.contains(where: { label.identifier.lowercased().contains($0) })
            }) {
                category = .roofOverview
                confidence = Double(bestRoof.confidence)
            }
        }

        return ClassificationOutput(
            category: category,
            confidence: confidence,
            draftFacts: facts
        )
    }

    private static func containsAny(_ text: String, terms: [String]) -> Bool {
        terms.contains { text.contains($0) }
    }

    private static func firstCapture(in text: String, pattern: String) -> String? {
        guard let regex = try? NSRegularExpression(pattern: pattern, options: [.caseInsensitive]) else {
            return nil
        }
        let range = NSRange(text.startIndex..<text.endIndex, in: text)
        guard let match = regex.firstMatch(in: text, options: [], range: range),
              match.numberOfRanges > 1,
              let captureRange = Range(match.range(at: 1), in: text) else {
            return nil
        }
        return String(text[captureRange])
    }
}

final class AppleVisionOCREngine: OnDeviceVisionService, @unchecked Sendable {
    static let displayName = "Frame & Text Assist"
    let engineName = AppleVisionOCREngine.displayName
    var isReady: Bool { true }

    func prepare() async throws {}

    func analyze(jpegData: Data, activeChecklist: AuditChecklist) async throws -> VisionRecognitionResult {
        let start = CFAbsoluteTimeGetCurrent()

        #if targetEnvironment(simulator)
        // Simulator builds use the lightweight stub path instead of running Vision pipelines.
        let elapsed = Int((CFAbsoluteTimeGetCurrent() - start) * 1000)
        return .empty(engineName: "\(engineName) (Sim Stub)", latencyMilliseconds: elapsed)
        #else
        return try await Task.detached(priority: .userInitiated) {
            let handler = VNImageRequestHandler(data: jpegData, options: [:])

            let textRequest = VNRecognizeTextRequest()
            textRequest.recognitionLevel = .accurate
            textRequest.usesLanguageCorrection = false
            if let supported = try? textRequest.supportedRecognitionLanguages() {
                let desired = ["de-DE", "en-US"].filter { supported.contains($0) }
                if !desired.isEmpty {
                    textRequest.recognitionLanguages = desired
                }
            }

            let classifyRequest = VNClassifyImageRequest()

            try handler.perform([textRequest, classifyRequest])

            let ocrLines = (textRequest.results ?? []).compactMap { observation in
                observation.topCandidates(1).first?.string
            }

            let imageLabels: [(identifier: String, confidence: Float)] = (classifyRequest.results ?? [])
                .prefix(8)
                .map { ($0.identifier, $0.confidence) }

            let classification = EquipmentTextClassifier.classify(
                ocrLines: ocrLines,
                imageLabels: imageLabels
            )

            let elapsed = Int((CFAbsoluteTimeGetCurrent() - start) * 1000)
            return VisionRecognitionResult(
                category: classification.category,
                confidence: classification.confidence,
                draftFacts: classification.draftFacts,
                readableText: ocrLines,
                latencyMilliseconds: elapsed,
                engineName: self.engineName
            )
        }.value
        #endif
    }
}
