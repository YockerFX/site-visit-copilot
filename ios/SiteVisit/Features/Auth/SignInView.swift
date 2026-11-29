import SwiftUI

/// Full-screen sign-in for the office account. Large fields and one big pill, so it
/// works with gloves-off-but-cold hands on a driveway as well as at a desk.
struct SignInView: View {
    @Bindable var container: AppContainer

    private enum Field: Hashable {
        case username
        case password
    }

    @State private var username = ""
    @State private var password = ""
    @State private var isSigningIn = false
    @State private var errorMessage: String?
    /// True when the server rejected the credentials: the message then belongs under the password field.
    @State private var errorIsFieldLevel = false
    @State private var showsServerSettings = false
    @FocusState private var focusedField: Field?

    private var canSubmit: Bool {
        SignInForm.canSubmit(username: username, password: password) && !isSigningIn
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xl) {
                VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
                    Text("Site Visit")
                        .font(ReonicTheme.Typography.label)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    ReonicScreenHeader(title: "Sign in", subtitle: "Use the account from your office.")
                }

                if let notice = container.config.sessionNotice {
                    messageRow(text: notice, systemImage: "info.circle.fill", color: ReonicTheme.Colors.textBody)
                }

                VStack(alignment: .leading, spacing: ReonicTheme.Spacing.md) {
                    VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
                        fieldLabel("Username")
                        TextField("Username", text: $username)
                            .textContentType(.username)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .submitLabel(.next)
                            .focused($focusedField, equals: .username)
                            .onSubmit { focusedField = .password }
                            .modifier(SignInFieldStyle(hasError: fieldHasError))
                    }

                    VStack(alignment: .leading, spacing: ReonicTheme.Spacing.xs) {
                        fieldLabel("Password")
                        SecureField("Password", text: $password)
                            .textContentType(.password)
                            .submitLabel(.go)
                            .focused($focusedField, equals: .password)
                            .onSubmit { startSignIn() }
                            .modifier(SignInFieldStyle(hasError: fieldHasError))

                        if let errorMessage, errorIsFieldLevel {
                            inlineFieldError(errorMessage)
                        }
                    }
                }

                if let errorMessage, !errorIsFieldLevel {
                    messageRow(
                        text: errorMessage,
                        systemImage: "exclamationmark.triangle.fill",
                        color: ReonicTheme.Colors.danger
                    )
                }

                ReonicPrimaryButton(
                    title: "Sign in",
                    minHeight: ReonicTheme.Metrics.fieldButtonHeight,
                    isLoading: isSigningIn,
                    isDisabled: !canSubmit && !isSigningIn
                ) {
                    startSignIn()
                }

                ReonicTertiaryButton(title: "Server settings", systemImage: "server.rack", minHeight: 60) {
                    showsServerSettings = true
                }
            }
            .padding(.horizontal, ReonicTheme.Spacing.xl)
            .padding(.top, ReonicTheme.Spacing.xxl * 2 + ReonicTheme.Spacing.xl)
            .padding(.bottom, ReonicTheme.Spacing.xxl)
        }
        .scrollBounceBehavior(.basedOnSize)
        .scrollDismissesKeyboard(.interactively)
        .background(ReonicTheme.Colors.canvas.ignoresSafeArea())
        .onChange(of: username) { _, _ in clearError() }
        .onChange(of: password) { _, _ in clearError() }
        .sheet(isPresented: $showsServerSettings) {
            ServerSettingsSheet(config: container.config)
        }
    }

    private var fieldHasError: Bool {
        errorMessage != nil && errorIsFieldLevel
    }

    private func clearError() {
        if errorMessage != nil {
            errorMessage = nil
            errorIsFieldLevel = false
        }
    }

    private func fieldLabel(_ text: String) -> some View {
        Text(text)
            .font(ReonicTheme.Typography.bodyStrong)
            .foregroundStyle(ReonicTheme.Colors.textBody)
    }

    /// Error text sits directly under the field it is about, with an icon so colour is not the only cue.
    private func inlineFieldError(_ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: ReonicTheme.Spacing.xs) {
            Image(systemName: "exclamationmark.circle.fill")
                .font(.body.weight(.semibold))
                .accessibilityHidden(true)
            Text(text)
                .font(ReonicTheme.Typography.body)
                .fixedSize(horizontal: false, vertical: true)
        }
        .foregroundStyle(ReonicTheme.Colors.danger)
        .accessibilityElement(children: .combine)
    }

    private func messageRow(text: String, systemImage: String, color: Color) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: ReonicTheme.Spacing.sm) {
            Image(systemName: systemImage)
                .font(.body.weight(.semibold))
                .foregroundStyle(color)
                .accessibilityHidden(true)
            Text(text)
                .font(ReonicTheme.Typography.body)
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(ReonicTheme.Spacing.md)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(ReonicTheme.Colors.secondarySurface)
        .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
        .accessibilityElement(children: .combine)
    }

    private func startSignIn() {
        guard canSubmit else { return }
        focusedField = nil
        errorMessage = nil
        errorIsFieldLevel = false
        isSigningIn = true
        let enteredUsername = username
        let enteredPassword = password
        Task {
            do {
                try await container.signIn(username: enteredUsername, password: enteredPassword)
                password = ""
            } catch {
                let mapped = SignInError.map(error)
                errorMessage = mapped.message
                errorIsFieldLevel = (mapped == .wrongCredentials || mapped == .missingFields)
            }
            isSigningIn = false
        }
    }
}

private struct SignInFieldStyle: ViewModifier {
    var hasError: Bool = false

    func body(content: Content) -> some View {
        content
            .font(ReonicTheme.Typography.instruction)
            .foregroundStyle(ReonicTheme.Colors.textPrimary)
            .padding(.horizontal, ReonicTheme.Spacing.md)
            .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
            .background(ReonicTheme.Colors.card)
            .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .stroke(
                        hasError ? ReonicTheme.Colors.danger : ReonicTheme.Colors.border,
                        lineWidth: hasError ? 1.5 : ReonicTheme.Metrics.borderWidth
                    )
            )
    }
}

/// The one setting needed before the first login: where the office server is.
private struct ServerSettingsSheet: View {
    @Bindable var config: AppConfig
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: ReonicTheme.Spacing.md) {
                    ReonicScreenHeader(title: "Server settings")
                    Text("Server address")
                        .font(ReonicTheme.Typography.bodyStrong)
                        .foregroundStyle(ReonicTheme.Colors.textBody)
                    TextField("http://localhost:8000", text: $config.backendBaseURLString)
                        .keyboardType(.URL)
                        .textContentType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .modifier(SignInFieldStyle())
                    Text("Ask your office for the address of the Site Visit server.")
                        .font(ReonicTheme.Typography.body)
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    ReonicPrimaryButton(title: "Done", minHeight: ReonicTheme.Metrics.minButtonHeight) {
                        dismiss()
                    }
                }
                .padding(24)
            }
            .background(ReonicTheme.Colors.canvas)
            .toolbar(.hidden, for: .navigationBar)
        }
        .presentationDragIndicator(.visible)
    }
}
