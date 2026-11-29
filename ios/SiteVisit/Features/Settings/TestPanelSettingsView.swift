import SwiftUI

struct TestPanelSettingsView: View {
    @Bindable var container: AppContainer
    @State private var didResetMessage: String?
    @State private var apiTokenInput: String = ""
    @State private var tokenStatusMessage: String?
    @State private var isCheckingVoiceHealth = false
    @State private var voiceHealthMessage: String?
    @State private var voiceHealthSucceeded = false
    @State private var showsAdvanced = false
    @State private var showsSignOutWarning = false

    var body: some View {
        @Bindable var config = container.config

        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xl) {
                    ReonicScreenHeader(title: "Settings")
                    accountCard
                    backendCard(config: $config)
                    advancedSection(config: $config)
                }
                .padding(.horizontal, ReonicTheme.Metrics.screenMargin)
                .padding(.top, ReonicTheme.Spacing.md)
                // Keeps the last card clear of the floating tab bar.
                .padding(.bottom, ReonicTheme.Metrics.tabBarClearance)
            }
            .background(ReonicTheme.Colors.canvas)
            .toolbar(.hidden, for: .navigationBar)
        }
    }

    /// Everything developer-ish lives behind one collapsed disclosure.
    private func advancedSection(config: Bindable<AppConfig>) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            DisclosureGroup(isExpanded: $showsAdvanced) {
                VStack(alignment: .leading, spacing: 16) {
                    Text("For developers and field testing.")
                        .font(ReonicTheme.Typography.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    runtimeCard
                    gemmaModelCard
                    voiceTranscriptionCard(config: config)
                    visionEngineCard(config: config)
                    offlineAndResetCard(config: config)
                    apiTokenCard
                }
                .padding(.top, 16)
            } label: {
                Text("Advanced")
                    .font(ReonicTheme.Typography.bodyStrong)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
            }
            .tint(ReonicTheme.Colors.textBody)
        }
    }

    private var apiTokenCard: some View {
        ReonicAccentCard {
            VStack(alignment: .leading, spacing: 12) {
                Label("Manual API token", systemImage: "key")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                VStack(alignment: .leading, spacing: 12) {
                    Text("For developers only. A manual API token replaces the sign-in session.")
                        .font(.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    VStack(alignment: .leading, spacing: 6) {
                        HStack {
                            Text("API TOKEN (KEYCHAIN)")
                                .font(.caption.weight(.bold))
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
                            .background(ReonicTheme.Colors.canvas)
                            .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                            .overlay(
                                RoundedRectangle(cornerRadius: 10, style: .continuous)
                                    .stroke(ReonicTheme.Colors.border, lineWidth: 1)
                            )

                        HStack(spacing: 10) {
                            ReonicPrimaryButton(
                                title: "Save Token",
                                systemImage: "checkmark.shield.fill",
                                minHeight: ReonicTheme.Metrics.minButtonHeight,
                                isDisabled: apiTokenInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                            ) {
                                do {
                                    try container.config.saveAPIToken(apiTokenInput)
                                    apiTokenInput = ""
                                    tokenStatusMessage = "API token saved to Keychain."
                                    Task {
                                    await container.offlineQueue.resumeAfterSignIn()
                                    await container.refreshSyncSnapshot()
                                }
                                } catch {
                                    tokenStatusMessage = error.localizedDescription
                                }
                            }

                            ReonicSecondaryButton(
                                title: "Clear",
                                systemImage: "trash",
                                foregroundColor: ReonicTheme.Colors.danger,
                                borderColor: ReonicTheme.Colors.danger
                            ) {
                                do {
                                    try container.config.clearAPIToken()
                                    apiTokenInput = ""
                                    tokenStatusMessage = "API token cleared from Keychain."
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
                    }
                }
            }
        }
    }

    private var accountCard: some View {
        ReonicCard(padding: 18) {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.sm) {
                Text("Account")
                    .font(ReonicTheme.Typography.label)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)

                if container.config.useMockBackend {
                    Text("Offline demo")
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)

                    Text("Demo visits are stored on this phone. No account needed.")
                        .font(ReonicTheme.Typography.caption)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)

                    ReonicTertiaryButton(title: "Use office server", minHeight: 48) {
                        // Leaving demo mode makes the sign-in screen appear (requiresSignIn).
                        container.config.useMockBackend = false
                    }
                } else if let session = container.config.session {
                    Text("Signed in as \(session.user.shownName)")
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)

                    ReonicSecondaryButton(
                        title: "Sign out",
                        foregroundColor: ReonicTheme.Colors.danger
                    ) {
                        requestSignOut()
                    }
                } else {
                    Text("Not signed in")
                        .font(ReonicTheme.Typography.title)
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)

                    ReonicPrimaryButton(
                        title: "Sign in",
                        minHeight: ReonicTheme.Metrics.minButtonHeight
                    ) {
                        // Clear any manual developer token so the sign-in sheet presents cleanly.
                        try? container.config.clearAPIToken()
                        container.config.useMockBackend = false
                    }
                }
            }
        }
        .alert("Uploads not finished", isPresented: $showsSignOutWarning) {
            Button("Sign out anyway", role: .destructive) {
                Task { await container.signOut() }
            }
            Button("Stay signed in", role: .cancel) {}
        } message: {
            Text(PendingUploads.signOutWarning(count: container.pendingUploadCount))
        }
    }

    private func requestSignOut() {
        Task {
            await container.refreshSyncSnapshot()
            if container.pendingUploadCount > 0 {
                showsSignOutWarning = true
            } else {
                await container.signOut()
            }
        }
    }

    private var runtimeCard: some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.accentIndigo) {
            VStack(alignment: .leading, spacing: 8) {
                Label("Runtime Environment", systemImage: "iphone")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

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

                if container.config.isDevBuild {
                    StatusBadge(
                        title: "Dev Build Flavor (Local Networking Enabled)",
                        systemImage: "hammer.fill",
                        foreground: ReonicTheme.Colors.accentIndigo,
                        background: ReonicTheme.Colors.secondarySurface
                    )
                }

                SyncStatusPill(snapshot: container.syncSnapshot)
            }
        }
    }

    private var gemmaModelCard: some View {
        let manager = container.gemmaModelManager
        return ReonicAccentCard(
            accentColor: manager.isModelInstalled ? ReonicTheme.Colors.success : ReonicTheme.Colors.warning
        ) {
            VStack(alignment: .leading, spacing: 10) {
                Label("Gemma 4 E2B Local Model", systemImage: "cpu.fill")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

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
                        .tint(ReonicTheme.Colors.primaryBlue)
                    ReonicSecondaryButton(title: "Cancel Download", systemImage: "xmark") {
                        manager.cancelDownload()
                    }
                } else if manager.isModelInstalled {
                    ReonicPrimaryButton(
                        title: manager.isEngineLoaded ? "Gemma Loaded on GPU" : "Warm Up Gemma on GPU",
                        systemImage: "bolt.fill",
                        fillColor: manager.isEngineLoaded ? ReonicTheme.Colors.success : ReonicTheme.Colors.primaryBlue,
                        minHeight: ReonicTheme.Metrics.minButtonHeight,
                        isLoading: manager.isWarmingUp
                    ) {
                        Task { await manager.warmUp(engine: container.gemmaEngine) }
                    }
                } else {
                    ReonicPrimaryButton(
                        title: "Download Gemma 4 E2B (2.58 GB)",
                        systemImage: "arrow.down.circle.fill",
                        minHeight: ReonicTheme.Metrics.minButtonHeight
                    ) {
                        manager.startDownload()
                    }
                }
            }
        }
        .onAppear {
            manager.refreshStatus()
        }
    }

    private func backendCard(config: Bindable<AppConfig>) -> some View {
        ReonicCard(padding: 18) {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.md) {
                Text("Connection")
                    .font(ReonicTheme.Typography.label)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)

                Toggle(isOn: config.useMockBackend) {
                    VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xxs) {
                        Text("Offline demo")
                            .font(ReonicTheme.Typography.bodyStrong)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        Text("Turn off to use the office server (sign-in required).")
                            .font(ReonicTheme.Typography.caption)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .tint(ReonicTheme.Colors.ink)
                .onChange(of: container.config.useMockBackend) { _, isMock in
                    Task {
                        if isMock {
                            // The demo backend needs no account, so uploads must not stay paused for sign-in.
                            await container.offlineQueue.resumeAfterSignIn()
                        }
                        await container.visitListViewModel.refresh()
                    }
                }

                if !container.config.useMockBackend {
                    VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
                        Text("Backend URL")
                            .font(ReonicTheme.Typography.bodyStrong)
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)

                        TextField("http://localhost:8000", text: config.backendBaseURLString)
                            .keyboardType(.URL)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .padding(ReonicTheme.Spacing.sm)
                            .background(ReonicTheme.Colors.canvas)
                            .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
                            .overlay(
                                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                                    .stroke(ReonicTheme.Colors.border, lineWidth: ReonicTheme.Metrics.borderWidth)
                            )
                    }
                }
            }
        }
    }

    private func voiceTranscriptionCard(config: Bindable<AppConfig>) -> some View {
        ReonicAccentCard(accentColor: ReonicTheme.Colors.accentIndigo) {
            VStack(alignment: .leading, spacing: 12) {
                Label("Voice Transcription (Gradium STT)", systemImage: "waveform.and.mic")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                Toggle(isOn: config.useLiveVoiceTranscription) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Use Live Gradium STT")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        Text(container.config.shouldUseLiveVoiceTranscription
                             ? "Uploads recorded 24 kHz WAV notes to /api/voice/transcribe."
                             : "Using deterministic offline mock transcription.")
                            .font(.caption)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }
                .tint(ReonicTheme.Colors.primaryBlue)

                VStack(alignment: .leading, spacing: 6) {
                    Text("VOICE BACKEND URL")
                        .font(.caption.weight(.bold))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)

                    #if targetEnvironment(simulator)
                    let placeholder = "http://localhost:8000"
                    #else
                    let placeholder = "http://10.6.67.39:8000"
                    #endif

                    TextField(placeholder, text: config.voiceBackendBaseURLString)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .padding(12)
                        .background(ReonicTheme.Colors.canvas)
                        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                        .overlay(
                            RoundedRectangle(cornerRadius: 10, style: .continuous)
                                .stroke(ReonicTheme.Colors.border, lineWidth: 1)
                        )
                }

                VStack(alignment: .leading, spacing: 6) {
                    Text("STT LANGUAGE")
                        .font(.caption.weight(.bold))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)

                    HStack(spacing: 10) {
                        ForEach([VoiceLanguage.de, VoiceLanguage.en]) { language in
                            let isSelected = container.config.voiceLanguage == language
                            Button {
                                container.config.voiceLanguage = language
                            } label: {
                                HStack(spacing: 6) {
                                    Image(systemName: isSelected ? "checkmark.circle.fill" : "circle")
                                        .foregroundStyle(isSelected ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.textSecondary)
                                    Text(language.displayName)
                                        .font(.subheadline.weight(.semibold))
                                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                }
                                .frame(maxWidth: .infinity, minHeight: ReonicTheme.Metrics.minButtonHeight)
                                .background(
                                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                                        .fill(isSelected ? ReonicTheme.Colors.secondarySurface : ReonicTheme.Colors.canvas)
                                )
                            }
                            .buttonStyle(.reonicPressable)
                        }
                    }
                }

                ReonicPrimaryButton(
                    title: "Check Voice Server (/health)",
                    systemImage: "heart.text.square.fill",
                    minHeight: ReonicTheme.Metrics.minButtonHeight,
                    isLoading: isCheckingVoiceHealth
                ) {
                    Task { await runVoiceHealthCheck() }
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

    private func visionEngineCard(config: Bindable<AppConfig>) -> some View {
        ReonicAccentCard {
            VStack(alignment: .leading, spacing: 10) {
                Label("On-Device Vision Engine", systemImage: "eye.fill")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                ForEach(OnDeviceAIEnginePreference.allCases) { engine in
                    let isSelected = container.config.aiEnginePreference == engine
                    Button {
                        container.config.aiEnginePreference = engine
                    } label: {
                        HStack(spacing: 10) {
                            Image(systemName: isSelected ? "checkmark.circle.fill" : "circle")
                                .foregroundStyle(isSelected ? ReonicTheme.Colors.primaryBlue : ReonicTheme.Colors.textSecondary)
                            Text(engine.label)
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            Spacer()
                        }
                        .padding(.horizontal, 12)
                        .frame(minHeight: 48)
                        .background(
                            RoundedRectangle(cornerRadius: 10, style: .continuous)
                                .fill(isSelected ? ReonicTheme.Colors.secondarySurface : ReonicTheme.Colors.canvas)
                        )
                    }
                    .buttonStyle(.reonicPressable)
                }
            }
        }
    }

    private func offlineAndResetCard(config: Bindable<AppConfig>) -> some View {
        ReonicAccentCard {
            VStack(alignment: .leading, spacing: 14) {
                Label("Field Testing Tools", systemImage: "wrench.and.screwdriver.fill")
                    .font(.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)

                Toggle(isOn: config.simulateOffline) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Simulate Offline Mode")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                        Text("Forces OfflineQueueService to queue uploads locally.")
                            .font(.caption)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }
                }
                .tint(ReonicTheme.Colors.warning)
                .onChange(of: container.config.simulateOffline) { _, newValue in
                    Task { await container.applyOfflineSimulation(newValue) }
                }

                ReonicSecondaryButton(
                    title: "Reset Local Demo Data",
                    systemImage: "arrow.counterclockwise",
                    foregroundColor: ReonicTheme.Colors.danger,
                    borderColor: ReonicTheme.Colors.danger
                ) {
                    Task {
                        await container.resetLocalDemoData()
                        didResetMessage = "Local checklists, photos, and queue reset."
                    }
                }

                if let didResetMessage {
                    StatusBadge(
                        title: didResetMessage,
                        systemImage: "checkmark.circle.fill",
                        foreground: ReonicTheme.Colors.success,
                        background: ReonicTheme.Colors.successTint
                    )
                }
            }
        }
    }
}
