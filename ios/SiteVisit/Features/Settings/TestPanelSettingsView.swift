import SwiftUI

struct TestPanelSettingsView: View {
    @Bindable var container: AppContainer
    @State private var didResetMessage: String?
    @State private var apiTokenInput: String = ""
    @State private var tokenStatusMessage: String?
    @State private var isCheckingVoiceHealth = false
    @State private var voiceHealthMessage: String?
    @State private var voiceHealthSucceeded = false
    @State private var expandedSection: SettingsCategory? = nil

    private enum SettingsCategory: String, CaseIterable, Identifiable {
        case runtime
        case backend
        case voice
        case vision
        case gemma
        var id: String { rawValue }
    }

    var body: some View {
        @Bindable var config = container.config

        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    headerSection
                    resetActionRow
                    modePillRow(config: $config)
                    categoryRows(config: $config)

                    if let didResetMessage {
                        StatusBadge(
                            title: didResetMessage,
                            systemImage: "checkmark.circle.fill",
                            foreground: ReonicTheme.Colors.success,
                            background: ReonicTheme.Colors.successTint
                        )
                    }
                }
                .padding(.horizontal, 18)
                .padding(.top, 14)
                .padding(.bottom, 120)
            }
            .background(ReonicTheme.Colors.canvas)
            .toolbar(.hidden, for: .navigationBar)
        }
    }

    // Dribbble left-screen header ("Settings" + "Uwe's Workspace" + squircle avatar)
    private var headerSection: some View {
        HStack(alignment: .center) {
            VStack(alignment: .leading, spacing: 4) {
                Text("Settings")
                    .font(ReonicTheme.Typography.largeTitle)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                Text("Uwe's Workspace")
                    .font(ReonicTheme.Typography.subhead)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }
            Spacer()
            ZStack {
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .fill(ReonicTheme.Colors.solarYellow)
                    .frame(width: 50, height: 50)
                Image(systemName: "person.fill")
                    .font(.title3.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.navy)
            }
            .overlay(
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
            )
        }
    }

    // Dribbble soft red pill action bar ("Reset Local Demo Data")
    private var resetActionRow: some View {
        HStack(spacing: 12) {
            Button {
                Task {
                    await container.resetLocalDemoData()
                    didResetMessage = "Local checklists, photos, signatures, and queue reset."
                }
            } label: {
                Text("Reset Demo Data")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.danger)
                    .frame(maxWidth: .infinity, minHeight: 44)
                    .background(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .fill(ReonicTheme.Colors.dangerTint)
                    )
            }
            .buttonStyle(.plain)

            Button {
                withAnimation(.easeInOut(duration: 0.2)) {
                    expandedSection = expandedSection == nil ? .backend : nil
                }
            } label: {
                Image(systemName: "line.3.horizontal")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                    .frame(width: 44, height: 44)
                    .background(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .fill(ReonicTheme.Colors.fill)
                    )
            }
            .buttonStyle(.plain)
        }
    }

    // Dribbble soft Indigo toggle pills (like "Dark Mode" chip)
    private func modePillRow(config: Bindable<AppConfig>) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                Button {
                    container.config.useMockBackend.toggle()
                    Task { await container.visitListViewModel.refresh() }
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: container.config.useMockBackend ? "sparkles" : "server.rack")
                            .font(.caption.weight(.semibold))
                        Text(container.config.useMockBackend ? "Mock Demo Mode" : "Live Backend")
                            .font(.caption.weight(.semibold))
                    }
                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 8)
                    .background(
                        RoundedRectangle(cornerRadius: 10, style: .continuous)
                            .fill(ReonicTheme.Colors.accentIndigoTint)
                    )
                }
                .buttonStyle(.plain)

                Button {
                    container.config.simulateOffline.toggle()
                    let newValue = container.config.simulateOffline
                    Task { await container.applyOfflineSimulation(newValue) }
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: container.config.simulateOffline ? "wifi.slash" : "wifi")
                            .font(.caption.weight(.semibold))
                        Text(container.config.simulateOffline ? "Offline Simulated" : "Online")
                            .font(.caption.weight(.semibold))
                    }
                    .foregroundStyle(container.config.simulateOffline ? ReonicTheme.Colors.warning : ReonicTheme.Colors.success)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 8)
                    .background(
                        RoundedRectangle(cornerRadius: 10, style: .continuous)
                            .fill(container.config.simulateOffline ? ReonicTheme.Colors.warningTint : ReonicTheme.Colors.successTint)
                    )
                }
                .buttonStyle(.plain)
            }
        }
    }

    // Dribbble rounded settings rows with circular Indigo icon badges
    private func categoryRows(config: Bindable<AppConfig>) -> some View {
        VStack(spacing: 12) {
            settingsAccordionRow(
                category: .backend,
                icon: "server.rack",
                title: "Backend Connection",
                subtitle: container.config.useMockBackend ? "Offline Demo Mode" : container.config.backendBaseURLString
            ) {
                backendDetails(config: config)
            }

            settingsAccordionRow(
                category: .voice,
                icon: "waveform.and.mic",
                title: "Voice & Gradium STT",
                subtitle: container.config.shouldUseLiveVoiceTranscription ? "Live STT · \(container.config.voiceLanguage.displayName)" : "Mock STT"
            ) {
                voiceDetails(config: config)
            }

            settingsAccordionRow(
                category: .vision,
                icon: "eye.fill",
                title: "On-Device Vision",
                subtitle: container.activeVisionEngineName
            ) {
                visionDetails(config: config)
            }

            settingsAccordionRow(
                category: .gemma,
                icon: "cpu.fill",
                title: "Gemma 4 Local Model",
                subtitle: container.gemmaModelManager.isModelInstalled ? "Installed & Ready" : "Not Downloaded"
            ) {
                gemmaDetails
            }

            settingsAccordionRow(
                category: .runtime,
                icon: "info.circle.fill",
                title: "Runtime & Sync Status",
                subtitle: container.syncSnapshot.pendingCount == 0 ? "All synced" : "\(container.syncSnapshot.pendingCount) pending"
            ) {
                runtimeDetails
            }
        }
    }

    private func settingsAccordionRow<Detail: View>(
        category: SettingsCategory,
        icon: String,
        title: String,
        subtitle: String,
        @ViewBuilder detail: () -> Detail
    ) -> some View {
        let isExpanded = expandedSection == category

        return VStack(alignment: .leading, spacing: 0) {
            Button {
                withAnimation(.easeInOut(duration: 0.22)) {
                    expandedSection = isExpanded ? nil : category
                }
            } label: {
                HStack(spacing: 14) {
                    ZStack {
                        Circle()
                            .fill(ReonicTheme.Colors.accentIndigo)
                            .frame(width: 44, height: 44)
                        Image(systemName: icon)
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(.white)
                    }

                    VStack(alignment: .leading, spacing: 2) {
                        Text(title)
                            .font(ReonicTheme.Typography.headline)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        Text(subtitle)
                            .font(.caption)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .lineLimit(1)
                    }

                    Spacer()

                    Image(systemName: isExpanded ? "chevron.down" : "chevron.right")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                }
                .padding(14)
            }
            .buttonStyle(.plain)

            if isExpanded {
                Divider()
                    .overlay(ReonicTheme.Colors.border)
                    .padding(.horizontal, 14)
                detail()
                    .padding(14)
            }
        }
        .background(
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .fill(ReonicTheme.Colors.fill)
        )
        .overlay(
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .strokeBorder(isExpanded ? ReonicTheme.Colors.accentIndigo.opacity(0.35) : ReonicTheme.Colors.border, lineWidth: 1)
        )
    }

    // MARK: - Expanded Details

    private var runtimeDetails: some View {
        VStack(alignment: .leading, spacing: 10) {
            #if targetEnvironment(simulator)
            StatusBadge(
                title: "iOS Simulator (Camera & Vision Stubbed)",
                systemImage: "laptopcomputer",
                foreground: ReonicTheme.Colors.warning,
                background: ReonicTheme.Colors.warningTint
            )
            #else
            StatusBadge(
                title: "Physical iPhone (Live Camera & Vision)",
                systemImage: "camera.metering.center.weighted",
                foreground: ReonicTheme.Colors.success,
                background: ReonicTheme.Colors.successTint
            )
            #endif

            Text("Active Vision Engine: \(container.activeVisionEngineName)")
                .font(.footnote)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)

            SyncStatusPill(snapshot: container.syncSnapshot)
        }
    }

    private var gemmaDetails: some View {
        let manager = container.gemmaModelManager
        return VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                StatusBadge(
                    title: GemmaRuntimeGuard.isCompiledWithLiteRTLM ? "LiteRT-LM Linked" : "LiteRT-LM Missing",
                    systemImage: GemmaRuntimeGuard.isCompiledWithLiteRTLM ? "checkmark.circle.fill" : "xmark.circle.fill",
                    foreground: GemmaRuntimeGuard.isCompiledWithLiteRTLM ? ReonicTheme.Colors.success : ReonicTheme.Colors.danger,
                    background: GemmaRuntimeGuard.isCompiledWithLiteRTLM ? ReonicTheme.Colors.successTint : ReonicTheme.Colors.dangerTint
                )
                StatusBadge(
                    title: manager.isModelInstalled ? "Model Ready" : "Model Missing",
                    systemImage: manager.isModelInstalled ? "internaldrive.fill" : "arrow.down.circle",
                    foreground: manager.isModelInstalled ? ReonicTheme.Colors.success : ReonicTheme.Colors.warning,
                    background: manager.isModelInstalled ? ReonicTheme.Colors.successTint : ReonicTheme.Colors.warningTint
                )
            }

            Text(manager.modelSizeLabel)
                .font(.footnote)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)

            if let msg = manager.statusMessage {
                Text(msg)
                    .font(.footnote.weight(.medium))
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
            }

            if manager.isDownloading {
                ProgressView(value: manager.downloadProgress)
                    .tint(ReonicTheme.Colors.accentIndigo)
                ReonicSecondaryButton(title: "Cancel Download", systemImage: "xmark") {
                    manager.cancelDownload()
                }
            } else if manager.isModelInstalled {
                ReonicPrimaryButton(
                    title: manager.isEngineLoaded ? "Gemma Loaded on GPU" : "Warm Up Gemma on GPU",
                    systemImage: "bolt.fill",
                    fillColor: manager.isEngineLoaded ? ReonicTheme.Colors.success : ReonicTheme.Colors.accentIndigo,
                    minHeight: 48,
                    isLoading: manager.isWarmingUp
                ) {
                    Task { await manager.warmUp(engine: container.gemmaEngine) }
                }
            } else {
                ReonicPrimaryButton(
                    title: "Download Gemma 4 E2B (2.58 GB)",
                    systemImage: "arrow.down.circle.fill",
                    minHeight: 48
                ) {
                    manager.startDownload()
                }
            }
        }
        .onAppear { manager.refreshStatus() }
    }

    private func backendDetails(config: Bindable<AppConfig>) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Toggle(isOn: config.useMockBackend) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Mock Offline Demo")
                        .font(.subheadline.weight(.semibold))
                    Text(container.config.useMockBackend
                         ? "Using local demo visits and simulated verification."
                         : "Connecting to live FastAPI server.")
                        .font(.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
            }
            .tint(ReonicTheme.Colors.accentIndigo)
            .onChange(of: container.config.useMockBackend) { _, _ in
                Task { await container.visitListViewModel.refresh() }
            }

            VStack(alignment: .leading, spacing: 6) {
                Text("BACKEND BASE URL")
                    .font(.caption2.weight(.bold))
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)

                TextField("http://localhost:8000", text: config.backendBaseURLString)
                    .keyboardType(.URL)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .padding(12)
                    .background(ReonicTheme.Colors.card)
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                    .overlay(
                        RoundedRectangle(cornerRadius: 10, style: .continuous)
                            .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
                    )
            }
        }
    }

    private func voiceDetails(config: Bindable<AppConfig>) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Toggle(isOn: config.useLiveVoiceTranscription) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Use Live Gradium STT")
                        .font(.subheadline.weight(.semibold))
                    Text("Uploads recorded WAV notes to /api/voice/transcribe.")
                        .font(.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                }
            }
            .tint(ReonicTheme.Colors.accentIndigo)

            TextField("http://localhost:8000", text: config.voiceBackendBaseURLString)
                .keyboardType(.URL)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .padding(12)
                .background(ReonicTheme.Colors.card)
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                        .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
                )

            HStack {
                Text("API TOKEN")
                    .font(.caption2.weight(.bold))
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                Spacer()
                StatusBadge(
                    title: container.config.apiTokenSourceLabel,
                    systemImage: container.config.hasStoredAPIToken ? "key.fill" : "key.slash",
                    foreground: container.config.hasStoredAPIToken ? ReonicTheme.Colors.success : ReonicTheme.Colors.warning,
                    background: container.config.hasStoredAPIToken ? ReonicTheme.Colors.successTint : ReonicTheme.Colors.warningTint
                )
            }

            SecureField("Enter backend API_TOKEN", text: $apiTokenInput)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .padding(12)
                .background(ReonicTheme.Colors.card)
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                        .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
                )

            HStack(spacing: 10) {
                ReonicPrimaryButton(
                    title: "Save Token",
                    systemImage: "checkmark.shield.fill",
                    minHeight: 46,
                    isDisabled: apiTokenInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                ) {
                    do {
                        try container.config.saveAPIToken(apiTokenInput)
                        apiTokenInput = ""
                        tokenStatusMessage = "API token saved to Keychain."
                    } catch {
                        tokenStatusMessage = error.localizedDescription
                    }
                }

                ReonicSecondaryButton(
                    title: "Clear",
                    systemImage: "trash",
                    foregroundColor: ReonicTheme.Colors.danger,
                    borderColor: ReonicTheme.Colors.danger.opacity(0.35),
                    minHeight: 46
                ) {
                    do {
                        try container.config.clearAPIToken()
                        apiTokenInput = ""
                        tokenStatusMessage = "API token cleared."
                    } catch {
                        tokenStatusMessage = error.localizedDescription
                    }
                }
            }

            if let tokenStatusMessage {
                Text(tokenStatusMessage)
                    .font(.caption)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
            }

            HStack(spacing: 10) {
                ForEach([VoiceLanguage.de, VoiceLanguage.en]) { language in
                    let isSelected = container.config.voiceLanguage == language
                    Button {
                        container.config.voiceLanguage = language
                    } label: {
                        HStack(spacing: 6) {
                            ReonicRadioIndicator(isSelected: isSelected)
                            Text(language.displayName)
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        }
                        .frame(maxWidth: .infinity, minHeight: 46)
                        .background(
                            RoundedRectangle(cornerRadius: 12, style: .continuous)
                                .fill(isSelected ? ReonicTheme.Colors.accentIndigoTint : ReonicTheme.Colors.card)
                        )
                    }
                    .buttonStyle(.plain)
                }
            }

            Toggle(isOn: config.speakReplies) {
                Text("Speak Copilot Replies (Gradium TTS)")
                    .font(.subheadline.weight(.semibold))
            }
            .tint(ReonicTheme.Colors.accentIndigo)

            HStack(spacing: 10) {
                ReonicPrimaryButton(
                    title: "Check /health",
                    systemImage: "heart.text.square.fill",
                    minHeight: 46,
                    isLoading: isCheckingVoiceHealth
                ) {
                    Task { await runVoiceHealthCheck() }
                }

                ReonicSecondaryButton(
                    title: "Test TTS",
                    systemImage: "speaker.wave.2.fill",
                    minHeight: 46
                ) {
                    Task {
                        await container.voiceCopilotViewModel.speakText(
                            "Hallo Uwe, die Verbindung zur Checkliste steht."
                        )
                    }
                }
            }

            if let voiceHealthMessage {
                StatusBadge(
                    title: voiceHealthMessage,
                    systemImage: voiceHealthSucceeded ? "checkmark.circle.fill" : "exclamationmark.triangle.fill",
                    foreground: voiceHealthSucceeded ? ReonicTheme.Colors.success : ReonicTheme.Colors.danger,
                    background: voiceHealthSucceeded ? ReonicTheme.Colors.successTint : ReonicTheme.Colors.dangerTint
                )
            }
        }
    }

    private func runVoiceHealthCheck() async {
        isCheckingVoiceHealth = true
        voiceHealthMessage = nil
        defer { isCheckingVoiceHealth = false }

        do {
            let status = try await container.liveVoiceTranscriptionService.checkHealth()
            voiceHealthSucceeded = status.isHealthy
            voiceHealthMessage = status.isHealthy
                ? "Healthy (\(status.engine))"
                : "Server reported not healthy (\(status.engine))"
        } catch {
            voiceHealthSucceeded = false
            voiceHealthMessage = error.localizedDescription
        }
    }

    private func visionDetails(config: Bindable<AppConfig>) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(OnDeviceAIEnginePreference.allCases) { engine in
                let isSelected = container.config.aiEnginePreference == engine
                Button {
                    container.config.aiEnginePreference = engine
                } label: {
                    HStack(spacing: 10) {
                        ReonicRadioIndicator(isSelected: isSelected)
                        Text(engine.label)
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        Spacer()
                    }
                    .padding(.horizontal, 12)
                    .frame(minHeight: 46)
                    .background(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .fill(isSelected ? ReonicTheme.Colors.accentIndigoTint : ReonicTheme.Colors.card)
                    )
                }
                .buttonStyle(.plain)
            }
        }
    }
}
