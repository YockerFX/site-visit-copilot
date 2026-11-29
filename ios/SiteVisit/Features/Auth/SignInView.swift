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
    @State private var showsServerSettings = false
    @FocusState private var focusedField: Field?

    private var canSubmit: Bool {
        SignInForm.canSubmit(username: username, password: password) && !isSigningIn
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                VStack(alignment: .leading, spacing: 8) {
                    Text("Site Visit")
                        .reonicEyebrow()
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    Text("Sign in")
                        .reonicHeadline()
                        .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    Text("Use the account from your office.")
                        .font(.system(size: 20))
                        .foregroundStyle(ReonicTheme.Colors.textBody)
                }

                if let notice = container.config.sessionNotice {
                    messageRow(text: notice, systemImage: "info.circle.fill", color: ReonicTheme.Colors.textBody)
                }

                VStack(alignment: .leading, spacing: 16) {
                    fieldLabel("Username")
                    TextField("Username", text: $username)
                        .textContentType(.username)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .submitLabel(.next)
                        .focused($focusedField, equals: .username)
                        .onSubmit { focusedField = .password }
                        .modifier(SignInFieldStyle())

                    fieldLabel("Password")
                    SecureField("Password", text: $password)
                        .textContentType(.password)
                        .submitLabel(.go)
                        .focused($focusedField, equals: .password)
                        .onSubmit { startSignIn() }
                        .modifier(SignInFieldStyle())
                }

                if let errorMessage {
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
            .padding(.horizontal, 24)
            .padding(.vertical, 32)
        }
        .scrollDismissesKeyboard(.interactively)
        .background(ReonicTheme.Colors.canvas.ignoresSafeArea())
        .sheet(isPresented: $showsServerSettings) {
            ServerSettingsSheet(config: container.config)
        }
    }

    private func fieldLabel(_ text: String) -> some View {
        Text(text)
            .font(.system(size: 17, weight: .semibold))
            .foregroundStyle(ReonicTheme.Colors.textBody)
            .padding(.bottom, -8)
    }

    private func messageRow(text: String, systemImage: String, color: Color) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: systemImage)
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(color)
                .accessibilityHidden(true)
            Text(text)
                .font(.system(size: 20))
                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(ReonicTheme.Colors.secondarySurface)
        .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
        .accessibilityElement(children: .combine)
    }

    private func startSignIn() {
        guard canSubmit else { return }
        focusedField = nil
        errorMessage = nil
        isSigningIn = true
        let enteredUsername = username
        let enteredPassword = password
        Task {
            do {
                try await container.signIn(username: enteredUsername, password: enteredPassword)
                password = ""
            } catch {
                errorMessage = SignInError.map(error).message
            }
            isSigningIn = false
        }
    }
}

private struct SignInFieldStyle: ViewModifier {
    func body(content: Content) -> some View {
        content
            .font(.system(size: 20))
            .foregroundStyle(ReonicTheme.Colors.textPrimary)
            .padding(.horizontal, 16)
            .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
            .background(ReonicTheme.Colors.card)
            .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .stroke(ReonicTheme.Colors.border, lineWidth: ReonicTheme.Metrics.borderWidth)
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
                VStack(alignment: .leading, spacing: 16) {
                    Text("Server address")
                        .font(.system(size: 17, weight: .semibold))
                        .foregroundStyle(ReonicTheme.Colors.textBody)
                    TextField("http://localhost:8000", text: $config.backendBaseURLString)
                        .keyboardType(.URL)
                        .textContentType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .modifier(SignInFieldStyle())
                    Text("Ask your office for the address of the Site Visit server.")
                        .font(.system(size: 17))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    ReonicPrimaryButton(title: "Done", minHeight: ReonicTheme.Metrics.minButtonHeight) {
                        dismiss()
                    }
                }
                .padding(24)
            }
            .background(ReonicTheme.Colors.canvas)
            .navigationTitle("Server settings")
            .navigationBarTitleDisplayMode(.inline)
        }
    }
}
