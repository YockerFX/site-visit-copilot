import SwiftUI
import UniformTypeIdentifiers

struct TestPanelSettingsView: View {
    @Bindable var container: AppContainer
    @State private var tokenInput: String = ""
    @State private var connectionStatusText: String?
    @State private var connectionStatusOK: Bool?
    @State private var isTestingConnection = false
    @State private var isFlushingQueue = false
    @State private var statusBanner: String?
    @State private var showExperimentalAI = false
    @State private var isShowingModelFilePicker = false

    var body: some View {
        NavigationStack {
            Form {
                connectionSection
                captureAndVoiceSection
                syncSection
                experimentalLocalAISection
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.large)
            .task {
                await container.refreshSyncSnapshot()
            }
            .fileImporter(
                isPresented: $isShowingModelFilePicker,
                allowedContentTypes: [.data, .item],
                allowsMultipleSelection: false
            ) { result in
                switch result {
                case .success(let urls):
                    if let url = urls.first {
                        container.gemmaModelManager.selectCustomModelFile(url)
                    }
                case .failure(let error):
                    statusBanner = "Model picker error: \(error.localizedDescription)"
                }
            }
        }
    }

    // MARK: - Section 1: Server & Data Source

    private var connectionSection: some View {
        Section {
            Toggle("Use Offline Demo Data", isOn: Binding(
                get: { container.config.useMockBackend },
                set: { newValue in
                    container.config.useMockBackend = newValue
                    Task { await container.handleBackendModeChanged() }
                }
            ))
            .accessibilityIdentifier("settings.mockBackend")

            if !container.config.useMockBackend {
                VStack(alignment: .leading, spacing: 6) {
                    Text("Backend URL")
                        .font(.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    TextField(AppConfig.defaultBaseURLString, text: Binding(
                        get: { container.config.backendBaseURLString },
                        set: { container.config.backendBaseURLString = $0 }
                    ))
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .keyboardType(.URL)
                    .accessibilityIdentifier("settings.backendURL")
                }

                VStack(alignment: .leading, spacing: 6) {
                    HStack {
                        Text("API Token")
                            .font(.caption)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        Spacer()
                        Text(container.config.apiTokenSourceLabel)
                            .font(.caption)
                            .foregroundStyle(
                                container.config.hasStoredAPIToken
                                    ? ReonicTheme.Colors.success
                                    : ReonicTheme.Colors.textSecondary
                            )
                    }

                    HStack(spacing: 8) {
                        SecureField("Paste API_TOKEN", text: $tokenInput)
                            .accessibilityIdentifier("settings.token")
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()

                        if !tokenInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                            Button("Save") {
                                do {
                                    try container.config.saveAPIToken(tokenInput)
                                    tokenInput = ""
                                    connectionStatusText = "Token saved in Keychain"
                                    connectionStatusOK = true
                                } catch {
                                    connectionStatusText = error.localizedDescription
                                    connectionStatusOK = false
                                }
                            }
                            .buttonStyle(.borderedProminent)
                            .controlSize(.small)
                            .accessibilityIdentifier("settings.saveToken")
                        } else if container.config.apiTokenSourceLabel == "Saved in Keychain" {
                            Button("Clear", role: .destructive) {
                                do {
                                    try container.config.clearAPIToken()
                                    connectionStatusText = "Keychain token cleared"
                                    connectionStatusOK = nil
                                } catch {
                                    connectionStatusText = error.localizedDescription
                                    connectionStatusOK = false
                                }
                            }
                            .buttonStyle(.bordered)
                            .controlSize(.small)
                        }
                    }
                }

                Button {
                    Task { await testBackendConnection() }
                } label: {
                    HStack {
                        Label("Test Connection", systemImage: "antenna.radiowaves.left.and.right")
                        Spacer()
                        if isTestingConnection {
                            ProgressView()
                        } else if let ok = connectionStatusOK {
                            Image(systemName: ok ? "checkmark.circle.fill" : "xmark.circle.fill")
                                .foregroundStyle(ok ? ReonicTheme.Colors.success : ReonicTheme.Colors.danger)
                        }
                    }
                }
                .disabled(isTestingConnection)
                .accessibilityIdentifier("settings.testConnection")

                if let connectionStatusText {
                    Text(connectionStatusText)
                        .accessibilityIdentifier("settings.connectionStatus")
                        .font(.footnote)
                        .foregroundStyle(connectionStatusOK == true ? ReonicTheme.Colors.success : ReonicTheme.Colors.danger)
                }
            }
        } header: {
            Text("Server Connection")
        } footer: {
            Text(
                container.config.useMockBackend
                    ? "Showing built-in offline fixtures. Turn off to connect to your local backend."
                    : "All visits, Gemini Vision checks, and Gradium voice transcription run on your configured server."
            )
        }
    }

    // MARK: - Section 2: Capture & Voice

    private var captureAndVoiceSection: some View {
        Section {
            Picker("Voice Language", selection: Binding(
                get: { container.config.voiceLanguage },
                set: { container.config.voiceLanguage = $0 }
            )) {
                ForEach(VoiceLanguage.allCases) { lang in
                    Text(lang.displayName).tag(lang)
                }
            }

            Toggle("On-Device Framing Assist", isOn: Binding(
                get: { container.config.isLocalVisionEnabled },
                set: { container.config.isLocalVisionEnabled = $0 }
            ))
            .accessibilityIdentifier("settings.framingAssist")
        } header: {
            Text("Walkthrough & Voice")
        } footer: {
            Text("Primary photo checks and hazard detection always run on backend Gemini Vision models. On-device framing assist is optional and off by default.")
        }
    }

    // MARK: - Section 3: Sync & Storage

    private var syncSection: some View {
        Section {
            LabeledContent("Network") {
                Text(container.syncSnapshot.isOnline ? "Online" : "Offline")
                    .foregroundStyle(container.syncSnapshot.isOnline ? ReonicTheme.Colors.success : ReonicTheme.Colors.warning)
            }

            LabeledContent("Pending Uploads") {
                Text("\(container.syncSnapshot.pendingCount)")
                    .monospacedDigit()
            }

            Toggle("Simulate Offline Mode", isOn: Binding(
                get: { container.config.simulateOffline },
                set: { newValue in
                    container.config.simulateOffline = newValue
                    Task { await container.applyOfflineSimulation(newValue) }
                }
            ))
            .accessibilityIdentifier("settings.simulateOffline")

            Button {
                Task {
                    isFlushingQueue = true
                    await container.offlineQueue.flushPendingJobs()
                    await container.refreshSyncSnapshot()
                    isFlushingQueue = false
                    statusBanner = "Sync queue checked."
                }
            } label: {
                HStack {
                    Text("Sync Pending Items")
                    Spacer()
                    if isFlushingQueue { ProgressView() }
                }
            }
            .disabled(isFlushingQueue || !container.syncSnapshot.isOnline)
            .accessibilityIdentifier("settings.syncNow")

            Button("Reset Local Cache", role: .destructive) {
                Task {
                    await container.resetLocalDemoData()
                    statusBanner = "Local cache cleared and visits reloaded."
                }
            }
            .accessibilityIdentifier("settings.reset")

            if let statusBanner {
                Text(statusBanner)
                    .accessibilityIdentifier("settings.statusBanner")
                    .font(.footnote)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
        } header: {
            Text("Sync & Storage")
        }
    }

    // MARK: - Section 4: Collapsed Experimental On-Device Models

    private var experimentalLocalAISection: some View {
        Section {
            DisclosureGroup("Experimental On-Device Models", isExpanded: $showExperimentalAI) {
                Picker("Engine", selection: Binding(
                    get: { container.config.aiEnginePreference },
                    set: { container.config.aiEnginePreference = $0 }
                )) {
                    ForEach(OnDeviceAIEnginePreference.allCases) { pref in
                        Text(pref.label).tag(pref)
                    }
                }

                LabeledContent("Active Engine", value: container.activeVisionEngineName)

                if container.config.aiEnginePreference == .gemmaLiteRT || container.config.aiEnginePreference == .auto {
                    let mgr = container.gemmaModelManager
                    LabeledContent("Gemma 4 E2B Model") {
                        Text(mgr.isModelInstalled ? mgr.modelSizeLabel : "Not downloaded")
                            .foregroundStyle(mgr.isModelInstalled ? ReonicTheme.Colors.success : ReonicTheme.Colors.textSecondary)
                    }

                    if !mgr.modelLocationLabel.isEmpty {
                        LabeledContent("Model File", value: mgr.modelLocationLabel)
                    }

                    if let msg = mgr.statusMessage {
                        Text(msg)
                            .font(.footnote)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }

                    Button("Select Model File from Files...") {
                        isShowingModelFilePicker = true
                    }

                    Button("Rescan App Documents") {
                        mgr.rescanForModel()
                    }

                    if mgr.hasCustomModelSelection {
                        Button("Clear Custom Model Path", role: .destructive) {
                            mgr.clearCustomModelFile()
                        }
                    }

                    if !mgr.isModelInstalled {
                        Button("Download Model (2.58 GB)") {
                            mgr.startDownload()
                        }
                        .disabled(mgr.isDownloading)
                    }
                }
            }
        }
    }

    private func testBackendConnection() async {
        isTestingConnection = true
        connectionStatusText = nil
        connectionStatusOK = nil
        defer { isTestingConnection = false }

        do {
            let ok = try await container.liveService.pingHealth()
            if ok {
                let visits = try await container.liveService.fetchVisits()
                await container.visitListViewModel.refresh()
                connectionStatusText = "Connected · \(visits.count) visit(s) available"
                connectionStatusOK = true
            } else {
                connectionStatusText = "Server responded not ready."
                connectionStatusOK = false
            }
        } catch {
            connectionStatusText = error.localizedDescription
            connectionStatusOK = false
        }
    }
}
