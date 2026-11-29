import SwiftUI
import UIKit

/// End-of-visit Customer Bundle Sign-Off flow.
/// Automatically flips the iPhone into landscape orientation so the customer can review
/// and finger-sign each completed checklist step as a bundle right before final audit submission.
struct CustomerSignOffView: View {
    let visitId: String
    let visitTitle: String
    let defaultSignerName: String
    let steps: [SignableBundleStep]
    let persistSignatureImage: (_ stepId: String, _ pngData: Data) async throws -> String
    let onSkipSignOff: () -> Void
    let onCompleteBundle: ([StepSignatureRecord]) -> Void

    @State private var currentStepIndex: Int = 0
    @State private var signerName: String
    @State private var strokesByStepId: [String: [SignatureStroke]] = [:]
    @State private var savedRecordsByStepId: [String: StepSignatureRecord] = [:]
    @State private var canvasSize: CGSize = CGSize(width: 600, height: 240)
    @State private var isLandscapeLocked = true
    @State private var isSaving = false
    @State private var saveError: String?

    init(
        visitId: String,
        visitTitle: String,
        defaultSignerName: String,
        steps: [SignableBundleStep],
        persistSignatureImage: @escaping (_ stepId: String, _ pngData: Data) async throws -> String,
        onSkipSignOff: @escaping () -> Void,
        onCompleteBundle: @escaping ([StepSignatureRecord]) -> Void
    ) {
        self.visitId = visitId
        self.visitTitle = visitTitle
        self.defaultSignerName = defaultSignerName
        self.steps = steps
        self.persistSignatureImage = persistSignatureImage
        self.onSkipSignOff = onSkipSignOff
        self.onCompleteBundle = onCompleteBundle
        self._signerName = State(initialValue: defaultSignerName)
    }

    private var currentStep: SignableBundleStep? {
        guard steps.indices.contains(currentStepIndex) else { return steps.first }
        return steps[currentStepIndex]
    }

    private var currentStrokesBinding: Binding<[SignatureStroke]> {
        let stepId = currentStep?.id ?? "default"
        return Binding(
            get: { strokesByStepId[stepId] ?? [] },
            set: { strokesByStepId[stepId] = $0 }
        )
    }

    private var currentStepHasInk: Bool {
        guard let step = currentStep else { return false }
        return !(strokesByStepId[step.id] ?? []).isEmpty || savedRecordsByStepId[step.id] != nil
    }

    private var signedCount: Int {
        steps.filter { step in
            savedRecordsByStepId[step.id] != nil || !(strokesByStepId[step.id] ?? []).isEmpty
        }.count
    }

    private var nextUnsignedStepIndex: Int? {
        for idx in steps.indices where idx != currentStepIndex {
            let id = steps[idx].id
            if savedRecordsByStepId[id] == nil && (strokesByStepId[id] ?? []).isEmpty {
                return idx
            }
        }
        return nil
    }

    private var isFinalStepAction: Bool {
        nextUnsignedStepIndex == nil
    }

    var body: some View {
        GeometryReader { proxy in
            let isWide = proxy.size.width > proxy.size.height

            VStack(spacing: 0) {
                topBar

                Divider().overlay(ReonicTheme.Colors.border)

                if isWide {
                    HStack(spacing: 0) {
                        bundleSidebar
                            .frame(width: min(300, max(230, proxy.size.width * 0.34)))
                        Divider().overlay(ReonicTheme.Colors.border)
                        signatureWorkspace
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    }
                } else {
                    VStack(spacing: 0) {
                        compactStepStrip
                        Divider().overlay(ReonicTheme.Colors.border)
                        signatureWorkspace
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    }
                }
            }
            .background(ReonicTheme.Colors.canvas)
        }
        .onAppear {
            isLandscapeLocked = true
            OrientationLock.shared.lockLandscape()
        }
        .onDisappear {
            OrientationLock.shared.restorePortrait()
        }
    }

    // MARK: - Top Bar

    private var topBar: some View {
        HStack(spacing: 12) {
            Button {
                OrientationLock.shared.restorePortrait()
                onSkipSignOff()
            } label: {
                HStack(spacing: 5) {
                    Image(systemName: "xmark")
                        .font(.caption.weight(.bold))
                    Text("Skip")
                        .font(.caption.weight(.semibold))
                }
                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                .padding(.horizontal, 12)
                .frame(height: 36)
                .background(Capsule().fill(ReonicTheme.Colors.fill))
            }
            .buttonStyle(.plain)

            VStack(alignment: .leading, spacing: 1) {
                Text("Customer Sign-Off · \(visitTitle)")
                    .font(ReonicTheme.Typography.headline)
                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                    .lineLimit(1)
                Text("Hand phone to customer to sign completed steps (\(signedCount)/\(steps.count))")
                    .font(.caption)
                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    .lineLimit(1)
            }

            Spacer(minLength: 8)

            // Flip screen toggle button
            Button {
                UIImpactFeedbackGenerator(style: .light).impactOccurred()
                isLandscapeLocked.toggle()
                if isLandscapeLocked {
                    OrientationLock.shared.lockLandscape()
                } else {
                    OrientationLock.shared.restorePortrait()
                }
            } label: {
                HStack(spacing: 5) {
                    Image(systemName: "rectangle.portrait.rotate")
                        .font(.caption.weight(.bold))
                    Text(isLandscapeLocked ? "Landscape" : "Flip Screen")
                        .font(.caption.weight(.semibold))
                }
                .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                .padding(.horizontal, 12)
                .frame(height: 36)
                .background(Capsule().fill(ReonicTheme.Colors.accentIndigoTint))
            }
            .buttonStyle(.plain)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .background(ReonicTheme.Colors.canvas)
    }

    // MARK: - Left Bundle Sidebar (Landscape)

    private var bundleSidebar: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Text("BUNDLE STEPS")
                        .font(.caption2.weight(.bold))
                        .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    Spacer()
                    ReonicChip(title: "\(signedCount)/\(steps.count) SIGNED")
                }

                ProgressView(
                    value: Double(signedCount),
                    total: Double(max(1, steps.count))
                )
                .tint(ReonicTheme.Colors.accentIndigo)

                ForEach(Array(steps.enumerated()), id: \.element.id) { index, step in
                    let isSelected = index == currentStepIndex
                    let isSigned = savedRecordsByStepId[step.id] != nil || !(strokesByStepId[step.id] ?? []).isEmpty

                    Button {
                        Task {
                            await persistCurrentStepIfDrawn()
                            currentStepIndex = index
                        }
                    } label: {
                        HStack(alignment: .center, spacing: 10) {
                            Capsule()
                                .fill(isSelected ? ReonicTheme.Colors.accentIndigo : (isSigned ? ReonicTheme.Colors.success : Color.clear))
                                .frame(width: 4, height: 34)

                            VStack(alignment: .leading, spacing: 2) {
                                Text("\(step.index). \(step.title)")
                                    .font(.subheadline.weight(.semibold))
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    .lineLimit(1)
                                Text(step.subtitle)
                                    .font(.caption2)
                                    .foregroundStyle(ReonicTheme.Colors.textSecondary)
                                    .lineLimit(1)
                            }

                            Spacer(minLength: 4)

                            Image(systemName: isSigned ? "checkmark.circle.fill" : "signature")
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(isSigned ? ReonicTheme.Colors.success : ReonicTheme.Colors.checkboxBorder)
                        }
                        .padding(.horizontal, 10)
                        .padding(.vertical, 9)
                        .background(
                            RoundedRectangle(cornerRadius: 12, style: .continuous)
                                .fill(isSelected ? ReonicTheme.Colors.accentIndigoTint.opacity(0.75) : ReonicTheme.Colors.fill)
                        )
                    }
                    .buttonStyle(.plain)
                }

                if let step = currentStep, !step.highlights.isEmpty {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("INCLUDED IN STEP \(step.index)")
                            .font(.caption2.weight(.bold))
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                            .padding(.top, 4)
                        ForEach(step.highlights, id: \.self) { line in
                            HStack(alignment: .top, spacing: 6) {
                                Circle()
                                    .fill(ReonicTheme.Colors.accentIndigo)
                                    .frame(width: 5, height: 5)
                                    .padding(.top, 5)
                                Text(line)
                                    .font(.caption)
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                        }
                    }
                    .padding(10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .fill(ReonicTheme.Colors.card)
                    )
                    .overlay(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
                    )
                }
            }
            .padding(12)
        }
        .background(ReonicTheme.Colors.canvas)
    }

    // MARK: - Compact Step Strip (Portrait fallback)

    private var compactStepStrip: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(Array(steps.enumerated()), id: \.element.id) { index, step in
                    let isSelected = index == currentStepIndex
                    let isSigned = savedRecordsByStepId[step.id] != nil || !(strokesByStepId[step.id] ?? []).isEmpty
                    Button {
                        Task {
                            await persistCurrentStepIfDrawn()
                            currentStepIndex = index
                        }
                    } label: {
                        HStack(spacing: 6) {
                            Image(systemName: isSigned ? "checkmark.circle.fill" : "\(step.index).circle.fill")
                                .font(.caption.weight(.bold))
                            Text(step.title)
                                .font(.caption.weight(.semibold))
                                .lineLimit(1)
                        }
                        .foregroundStyle(isSelected ? .white : (isSigned ? ReonicTheme.Colors.success : ReonicTheme.Colors.textPrimary))
                        .padding(.horizontal, 12)
                        .padding(.vertical, 8)
                        .background(
                            Capsule().fill(
                                isSelected ? ReonicTheme.Colors.accentIndigo
                                    : (isSigned ? ReonicTheme.Colors.successTint : ReonicTheme.Colors.fill)
                            )
                        )
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
        }
    }

    // MARK: - Right Main Signature Workspace

    private var signatureWorkspace: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let step = currentStep {
                HStack(alignment: .center, spacing: 10) {
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 4) {
                            Text("Customer Signature · \(step.title)")
                                .font(ReonicTheme.Typography.headline)
                                .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                .lineLimit(1)
                            Text("*")
                                .font(ReonicTheme.Typography.headline)
                                .foregroundStyle(ReonicTheme.Colors.nowRed)
                        }
                        Text("Step \(step.index) of \(steps.count) · \(step.subtitle)")
                            .font(.caption)
                            .foregroundStyle(ReonicTheme.Colors.textSecondary)
                    }

                    Spacer(minLength: 8)

                    HStack(spacing: 6) {
                        Image(systemName: "person.fill")
                            .font(.caption)
                            .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                        TextField("Customer name", text: $signerName)
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(ReonicTheme.Colors.textPrimary)
                            .frame(width: 140)
                    }
                    .padding(.horizontal, 10)
                    .padding(.vertical, 7)
                    .background(
                        RoundedRectangle(cornerRadius: 10, style: .continuous)
                            .fill(ReonicTheme.Colors.fill)
                    )
                }

                ZStack(alignment: .topTrailing) {
                    SignaturePadView(
                        strokes: currentStrokesBinding,
                        canvasSize: $canvasSize,
                        placeholder: "Customer signs \"\(step.title)\" with finger"
                    )

                    if currentStepHasInk {
                        HStack(spacing: 6) {
                            Button {
                                var list = strokesByStepId[step.id] ?? []
                                if !list.isEmpty {
                                    list.removeLast()
                                    strokesByStepId[step.id] = list
                                }
                                if list.isEmpty {
                                    savedRecordsByStepId[step.id] = nil
                                }
                            } label: {
                                Label("Undo", systemImage: "arrow.uturn.backward")
                                    .font(.caption.weight(.semibold))
                                    .foregroundStyle(ReonicTheme.Colors.textPrimary)
                                    .padding(.horizontal, 10)
                                    .padding(.vertical, 6)
                                    .background(Capsule().fill(ReonicTheme.Colors.fill))
                            }
                            .buttonStyle(.plain)

                            Button {
                                strokesByStepId[step.id] = []
                                savedRecordsByStepId[step.id] = nil
                            } label: {
                                Label("Clear", systemImage: "trash")
                                    .font(.caption.weight(.semibold))
                                    .foregroundStyle(ReonicTheme.Colors.danger)
                                    .padding(.horizontal, 10)
                                    .padding(.vertical, 6)
                                    .background(Capsule().fill(ReonicTheme.Colors.dangerTint))
                            }
                            .buttonStyle(.plain)
                        }
                        .padding(10)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)

                if let saveError {
                    Text(saveError)
                        .font(.caption.weight(.medium))
                        .foregroundStyle(ReonicTheme.Colors.danger)
                }

                bottomActionRow
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
    }

    private var bottomActionRow: some View {
        HStack(spacing: 10) {
            if currentStepIndex > 0 {
                Button {
                    Task {
                        await persistCurrentStepIfDrawn()
                        currentStepIndex = max(0, currentStepIndex - 1)
                    }
                } label: {
                    HStack(spacing: 5) {
                        Image(systemName: "chevron.left")
                        Text("Back")
                    }
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.accentIndigo)
                    .padding(.horizontal, 16)
                    .frame(height: 48)
                    .background(Capsule().fill(ReonicTheme.Colors.card))
                    .overlay(Capsule().strokeBorder(ReonicTheme.Colors.border, lineWidth: 1))
                }
                .buttonStyle(.plain)
            }

            ReonicPrimaryButton(
                title: isFinalStepAction
                    ? "Confirm Bundle & Submit (\(signedCount)/\(steps.count))"
                    : "Sign & Next Step (\(currentStepIndex + 1)/\(steps.count))",
                systemImage: isFinalStepAction ? "checkmark.seal.fill" : "arrow.right",
                fillColor: isFinalStepAction ? ReonicTheme.Colors.success : ReonicTheme.Colors.accentIndigo,
                minHeight: 48,
                isLoading: isSaving,
                isDisabled: !currentStepHasInk
            ) {
                Task { await handlePrimaryAdvance() }
            }
        }
    }

    // MARK: - Persistence & Flow

    private func persistCurrentStepIfDrawn() async {
        guard let step = currentStep else { return }
        let strokes = strokesByStepId[step.id] ?? []
        guard !strokes.isEmpty else { return }

        guard let pngData = SignatureRenderer.renderPNG(
            strokes: strokes,
            canvasSize: CGSize(width: max(400, canvasSize.width), height: max(180, canvasSize.height))
        ) else { return }

        do {
            let savedPath = try await persistSignatureImage(step.id, pngData)
            let cleanedSigner = signerName.trimmingCharacters(in: .whitespacesAndNewlines)
            savedRecordsByStepId[step.id] = StepSignatureRecord(
                id: "sig-\(visitId)-\(step.id)",
                visitId: visitId,
                stepId: step.id,
                stepTitle: step.title,
                signerName: cleanedSigner.isEmpty ? "Homeowner" : cleanedSigner,
                signedAt: Date(),
                localImagePath: savedPath,
                strokeCount: strokes.count
            )
            saveError = nil
        } catch {
            saveError = error.localizedDescription
        }
    }

    private func handlePrimaryAdvance() async {
        isSaving = true
        defer { isSaving = false }

        await persistCurrentStepIfDrawn()
        guard saveError == nil else { return }

        UINotificationFeedbackGenerator().notificationOccurred(.success)

        if let nextIdx = nextUnsignedStepIndex {
            withAnimation(.easeInOut(duration: 0.2)) {
                currentStepIndex = nextIdx
            }
            return
        }

        // All steps in the bundle have been signed — restore portrait and complete!
        let orderedRecords = steps.compactMap { savedRecordsByStepId[$0.id] }
        OrientationLock.shared.restorePortrait()
        onCompleteBundle(orderedRecords)
    }
}
