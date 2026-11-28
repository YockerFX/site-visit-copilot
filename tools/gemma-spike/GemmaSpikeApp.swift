// Gemma 4 E2B on-device spike (LiteRT-LM Swift API). Single file, throwaway code.
//
// API facts are taken from the LiteRT-LM Swift sources on GitHub main
// (swift/Config.swift, Engine.swift, Conversation.swift, Message.swift, Benchmark.swift,
// ExperimentalFlags.swift) and the Swift guide. Anything not verified is marked TODO/UNVERIFIED.
//   Guide:   https://developers.google.com/edge/litert-lm/swift
//   Sources: https://github.com/google-ai-edge/LiteRT-LM/tree/main/swift
//
// Setup: see README.md in this folder. Needs SPM package
// https://github.com/google-ai-edge/LiteRT-LM.git (product "LiteRTLM"), iOS 17 target,
// and the model file gemma-4-E2B-it.litertlm in the app's Documents folder (or in the app bundle).

import Darwin
import LiteRTLM
import PhotosUI
import SwiftUI
import UIKit

// MARK: - Spike configuration (edit here)

enum Spike {
    static let modelFileName = "gemma-4-E2B-it.litertlm"
    /// Hard cap on generated tokens (verified parameter: Conversation.sendMessageStream(maxOutputTokens:)).
    /// The target is <= 100 tokens of JSON; 128 leaves slack so the JSON is not cut off.
    static let maxOutputTokens = 128
    /// KV-cache size = input + output tokens (EngineConfig.maxNumTokens).
    static let maxNumTokens = 2048
    /// Longest side of the image handed to the model. Smaller = faster, but nameplate text gets unreadable.
    static let imageMaxDimension: CGFloat = 1024
    /// Gemma 4 vision token budget; allowed values per ExperimentalFlags docs: 70, 140, 280, 560, 1120.
    /// nil = engine default (no limit). Lower = faster prefill.
    static let visualTokenBudget: Int32? = 280

    static let prompt = """
    You are inspecting one photo taken during a site visit for a German heat pump / PV installation.
    Return ONLY a single JSON object, no markdown, no commentary, in exactly this shape:
    {"category": "<meter_cabinet|main_fuse_label|heater_nameplate|roof|other>",
     "facts": [{"key": "<key>", "value": "<value>", "confidence": <0..1>}],
     "readable_text": ["<text visible in the photo>"]}

    Allowed fact keys and values:
    - meter_cabinet.age_class: pre_1990 | 1990_2010 | post_2010 | unknown
    - meter_cabinet.fuse_type: screw | breaker | unknown
    - meter_cabinet.free_space: yes | no | unknown
    - house_connection.main_fuse_a: a number (amperes) or unknown

    Rules: Only include facts you can actually see in the photo. If you are not sure, answer "unknown"
    instead of guessing. Put short text you can read (labels, ratings, brand names) into readable_text.
    """
}

// MARK: - Memory

/// Resident memory as charged by the system (phys_footprint, the number jetsam looks at).
func physFootprintMB() -> Double {
    var info = task_vm_info_data_t()
    var count = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / MemoryLayout<natural_t>.size)
    let kr = withUnsafeMutablePointer(to: &info) {
        $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
            task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), $0, &count)
        }
    }
    guard kr == KERN_SUCCESS else { return -1 }
    return Double(info.phys_footprint) / 1_048_576.0
}

/// Remaining headroom before the per-app limit (os_proc_available_memory, iOS 13+).
func availableMemoryMB() -> Double {
    Double(os_proc_available_memory()) / 1_048_576.0
}

// MARK: - Model runner

enum VisionBackendChoice: String, CaseIterable, Identifiable {
    case cpu = "Vision: CPU (as in guide)"
    case gpu = "Vision: GPU"
    var id: String { rawValue }
}

@MainActor
final class Runner: ObservableObject {
    @Published var status = "Model not loaded"
    @Published var rawOutput = ""
    @Published var loadSeconds: Double?
    @Published var ttftSeconds: Double?
    @Published var totalSeconds: Double?
    @Published var outputChunks = 0
    @Published var memNowMB = 0.0
    @Published var memPeakMB = 0.0
    @Published var memBeforeLoadMB = 0.0
    @Published var availMemMB = 0.0
    @Published var benchmarkText = ""
    @Published var busy = false
    @Published var jsonValid: Bool?

    @Published var useMTP = false
    @Published var visionChoice: VisionBackendChoice = .cpu

    private var engine: Engine?
    private var peakTask: Task<Void, Never>?

    /// Model location: Documents (copied via Finder / Xcode container) first, then app bundle.
    private func modelPath() -> String? {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
            .appendingPathComponent(Spike.modelFileName).path
        if FileManager.default.fileExists(atPath: docs) { return docs }
        if let bundled = Bundle.main.path(forResource: "gemma-4-E2B-it", ofType: "litertlm") { return bundled }
        return nil
    }

    func loadModel() async {
        guard !busy else { return }
        busy = true
        defer { busy = false }
        guard let path = modelPath() else {
            status = "Model file not found. Put \(Spike.modelFileName) in the app's Documents folder (see README)."
            return
        }
        status = "Loading (first GPU load can take a while)..."
        memBeforeLoadMB = physFootprintMB()
        startPeakTracking(reset: true)
        let t0 = Date()
        do {
            ExperimentalFlags.optIntoExperimentalAPIs()
            // Benchmark info (init time, TTFT, tok/s) is gated behind this experimental flag. [verified in ExperimentalFlags.swift]
            ExperimentalFlags.enableBenchmark = true

            let cacheDir = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].path
            let config = try EngineConfig(
                modelPath: path,
                backend: .gpu,  // Metal. [verified: Swift guide + Config.swift]
                visionBackend: visionChoice == .gpu ? Backend.gpu : Backend.cpu(),  // required for image input. [verified: Swift guide]
                maxNumTokens: Spike.maxNumTokens,
                cacheDir: cacheDir,
                // MTP / speculative decoding. [verified in Config.swift on main; the guide still shows the deprecated
                // ExperimentalFlags.enableSpeculativeDecoding = true]. If your resolved package version does not know
                // `speculativeDecodingConfig`, delete this argument and use the deprecated flag instead.
                speculativeDecodingConfig: useMTP ? SpeculativeDecodingConfig(mode: .on) : nil
            )
            let engine = Engine(engineConfig: config)
            try await engine.initialize()  // heavy, runs on the Engine actor, not the main thread
            self.engine = engine
            loadSeconds = Date().timeIntervalSince(t0)
            status = "Model loaded (GPU, \(visionChoice == .gpu ? "vision GPU" : "vision CPU"), MTP \(useMTP ? "on" : "off"))"
        } catch {
            status = "LOAD FAILED: \(error)"
        }
        stopPeakTracking()
        memNowMB = physFootprintMB()
        availMemMB = availableMemoryMB()
    }

    func run(photoData: Data) async {
        guard let engine, !busy else { return }
        busy = true
        defer { busy = false }
        rawOutput = ""; ttftSeconds = nil; totalSeconds = nil; outputChunks = 0
        benchmarkText = ""; jsonValid = nil

        // Downscale + re-encode as JPEG (HEIC input is not documented as supported), pass as a file path.
        guard let jpegURL = Self.preparedJPEG(from: photoData, maxDimension: Spike.imageMaxDimension) else {
            status = "Could not decode the photo"
            return
        }

        status = "Running..."
        startPeakTracking(reset: true)
        let t0 = Date()
        do {
            // Fresh conversation per photo so the KV cache does not accumulate.
            let convConfig = ConversationConfig(visualTokenBudget: Spike.visualTokenBudget)
            let conversation = try await engine.createConversation(with: convConfig)

            // Image first, then text. [verified: Swift guide multimodal example + Message.swift]
            let message = Message(contents: [.imageFile(jpegURL.path), .text(Spike.prompt)])

            // Streaming. Each chunk is a Message; the guide prints chunk.toString with terminator "".
            // TODO(UNVERIFIED): whether chunks are deltas (guide implies yes) or cumulative; if the output looks
            // duplicated, switch to `rawOutput = chunk.toString`.
            for try await chunk in conversation.sendMessageStream(message, maxOutputTokens: Spike.maxOutputTokens) {
                let piece = chunk.toString
                if ttftSeconds == nil, !piece.isEmpty { ttftSeconds = Date().timeIntervalSince(t0) }
                rawOutput += piece
                outputChunks += 1
            }
            totalSeconds = Date().timeIntervalSince(t0)

            // Engine-side numbers. [verified: Conversation.getBenchmarkInfo + BenchmarkInfo fields in Benchmark.swift]
            // Requires ExperimentalFlags.enableBenchmark = true before the engine/conversation was created.
            if let b = try? conversation.getBenchmarkInfo() {
                benchmarkText = String(
                    format: "engine TTFT %.2fs | prefill %d tok @ %.0f tok/s | decode %d tok @ %.1f tok/s",
                    b.timeToFirstTokenInSecond, b.lastPrefillTokenCount, b.lastPrefillTokensPerSecond,
                    b.lastDecodeTokenCount, b.lastDecodeTokensPerSecond)
            } else {
                benchmarkText = "getBenchmarkInfo unavailable (flag not honored?)"
            }

            jsonValid = Self.looksLikeValidJSON(rawOutput)
            status = "Done"
        } catch {
            totalSeconds = Date().timeIntervalSince(t0)
            status = "RUN FAILED: \(error)"
        }
        stopPeakTracking()
        memNowMB = physFootprintMB()
        availMemMB = availableMemoryMB()
    }

    // Poll phys_footprint every 100 ms; the peak is what jetsam cares about.
    private func startPeakTracking(reset: Bool) {
        if reset { memPeakMB = physFootprintMB() }
        peakTask?.cancel()
        peakTask = Task { [weak self] in
            while !Task.isCancelled {
                let m = physFootprintMB()
                await MainActor.run {
                    guard let self else { return }
                    self.memNowMB = m
                    if m > self.memPeakMB { self.memPeakMB = m }
                    self.availMemMB = availableMemoryMB()
                }
                try? await Task.sleep(nanoseconds: 100_000_000)
            }
        }
    }

    private func stopPeakTracking() {
        peakTask?.cancel()
        peakTask = nil
    }

    private static func preparedJPEG(from data: Data, maxDimension: CGFloat) -> URL? {
        guard let image = UIImage(data: data) else { return nil }
        let longest = max(image.size.width, image.size.height)
        let scale = min(1, maxDimension / longest)
        let target = CGSize(width: image.size.width * scale, height: image.size.height * scale)
        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1  // pixel size == target size
        let resized = UIGraphicsImageRenderer(size: target, format: format).image { _ in
            image.draw(in: CGRect(origin: .zero, size: target))
        }
        guard let jpeg = resized.jpegData(compressionQuality: 0.85) else { return nil }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("spike-photo.jpg")
        do { try jpeg.write(to: url, options: .atomic) } catch { return nil }
        return url
    }

    /// Tolerates a ```json fence; strict otherwise. Only checks that it parses, not the schema.
    private static func looksLikeValidJSON(_ s: String) -> Bool {
        var t = s.trimmingCharacters(in: .whitespacesAndNewlines)
        if t.hasPrefix("```") {
            t = t.replacingOccurrences(of: "```json", with: "").replacingOccurrences(of: "```", with: "")
                .trimmingCharacters(in: .whitespacesAndNewlines)
        }
        guard let d = t.data(using: .utf8) else { return false }
        return (try? JSONSerialization.jsonObject(with: d)) is [String: Any]
    }
}

// MARK: - UI

@main
struct GemmaSpikeApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}

struct ContentView: View {
    @StateObject private var runner = Runner()
    @State private var pickerItem: PhotosPickerItem?
    @State private var previewImage: UIImage?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text("Gemma 4 E2B spike").font(.title2).bold()
                Text(runner.status).font(.footnote).foregroundStyle(.secondary)

                Toggle("MTP (speculative decoding)", isOn: $runner.useMTP).disabled(runner.busy)
                Picker("Vision backend", selection: $runner.visionChoice) {
                    ForEach(VisionBackendChoice.allCases) { Text($0.rawValue).tag($0) }
                }
                .pickerStyle(.segmented).disabled(runner.busy)

                Button("1. Load model (GPU)") { Task { await runner.loadModel() } }
                    .buttonStyle(.borderedProminent).disabled(runner.busy)

                PhotosPicker(selection: $pickerItem, matching: .images) {
                    Label("2. Pick photo and run", systemImage: "photo")
                }
                .buttonStyle(.borderedProminent).disabled(runner.busy)
                .onChange(of: pickerItem) { _, item in
                    guard let item else { return }
                    Task {
                        guard let data = try? await item.loadTransferable(type: Data.self) else {
                            runner.status = "Could not load photo data"
                            return
                        }
                        previewImage = UIImage(data: data)
                        await runner.run(photoData: data)
                    }
                }

                if let img = previewImage {
                    Image(uiImage: img).resizable().scaledToFit().frame(maxHeight: 160)
                }

                GroupBox("Numbers (copy into README table)") {
                    VStack(alignment: .leading, spacing: 4) {
                        row("load time", runner.loadSeconds, "s")
                        row("time to first token (wall)", runner.ttftSeconds, "s")
                        row("total per photo (wall)", runner.totalSeconds, "s")
                        row("stream chunks", Double(runner.outputChunks), "")
                        row("mem before load", runner.memBeforeLoadMB, "MB")
                        row("mem now (phys_footprint)", runner.memNowMB, "MB")
                        row("mem PEAK (100 ms poll)", runner.memPeakMB, "MB")
                        row("os_proc_available_memory", runner.availMemMB, "MB")
                        if !runner.benchmarkText.isEmpty {
                            Text(runner.benchmarkText).font(.caption.monospaced())
                        }
                        if let ok = runner.jsonValid {
                            Text(ok ? "JSON parses: YES" : "JSON parses: NO").font(.caption).bold()
                        }
                    }
                }

                GroupBox("Raw output") {
                    Text(runner.rawOutput.isEmpty ? "(empty)" : runner.rawOutput)
                        .font(.caption.monospaced()).textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
            .padding()
        }
    }

    private func row(_ label: String, _ value: Double?, _ unit: String) -> some View {
        HStack {
            Text(label).font(.caption)
            Spacer()
            Text(value.map { String(format: "%.2f %@", $0, unit) } ?? "-").font(.caption.monospaced())
        }
    }
}
