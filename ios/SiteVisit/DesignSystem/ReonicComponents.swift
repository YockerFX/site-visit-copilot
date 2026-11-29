import SwiftUI
import UIKit

// MARK: - Tactile Native iOS Button Styles

struct ReonicTactileButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.985 : 1.0)
            .opacity(configuration.isPressed ? 0.86 : 1.0)
            .animation(.easeOut(duration: 0.14), value: configuration.isPressed)
    }
}

struct ReonicPrimaryButton: View {
    let title: String
    var systemImage: String?
    var tint: Color = ReonicTheme.Colors.primaryBlue
    var isDisabled: Bool = false
    var isLoading: Bool = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 8) {
                if isLoading {
                    ProgressView()
                        .tint(.white)
                } else if let systemImage {
                    Image(systemName: systemImage)
                        .font(.body.weight(.semibold))
                }
                Text(title)
                    .font(.body.weight(.semibold))
                    .lineLimit(1)
            }
            .foregroundStyle(.white)
            .frame(maxWidth: .infinity)
            .frame(minHeight: ReonicTheme.Metrics.primaryCTAHeight)
            .padding(.horizontal, 16)
            .background(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.buttonCornerRadius, style: .continuous)
                    .fill(isDisabled ? Color(UIColor.systemGray4) : tint)
            )
        }
        .buttonStyle(ReonicTactileButtonStyle())
        .disabled(isDisabled || isLoading)
    }
}

struct ReonicSecondaryButton: View {
    let title: String
    var systemImage: String?
    var foreground: Color = ReonicTheme.Colors.primaryBlue
    var isDisabled: Bool = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 8) {
                if let systemImage {
                    Image(systemName: systemImage)
                        .font(.subheadline.weight(.semibold))
                }
                Text(title)
                    .font(.body.weight(.medium))
                    .lineLimit(1)
            }
            .foregroundStyle(isDisabled ? ReonicTheme.Colors.textTertiary : foreground)
            .frame(maxWidth: .infinity)
            .frame(minHeight: ReonicTheme.Metrics.minButtonHeight)
            .padding(.horizontal, 16)
            .background(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.buttonCornerRadius, style: .continuous)
                    .fill(ReonicTheme.Colors.card)
            )
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.buttonCornerRadius, style: .continuous)
                    .strokeBorder(ReonicTheme.Colors.border, lineWidth: 1)
            )
        }
        .buttonStyle(ReonicTactileButtonStyle())
        .disabled(isDisabled)
    }
}

// MARK: - Clean Native Surface Container

struct ReonicCard<Content: View>: View {
    var padding: CGFloat = ReonicTheme.Metrics.cardPadding
    let content: Content

    init(padding: CGFloat = ReonicTheme.Metrics.cardPadding, @ViewBuilder content: () -> Content) {
        self.padding = padding
        self.content = content()
    }

    var body: some View {
        content
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .fill(ReonicTheme.Colors.card)
            )
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .strokeBorder(ReonicTheme.Colors.border, lineWidth: 0.5)
            )
    }
}

// MARK: - Subtle Status Dot & Indicator (Replaces Cluttered Oval Pills)

struct StatusIndicatorLabel: View {
    let text: String
    let color: Color
    var systemImage: String?

    var body: some View {
        HStack(spacing: 5) {
            if let systemImage {
                Image(systemName: systemImage)
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(color)
            } else {
                Circle()
                    .fill(color)
                    .frame(width: 7, height: 7)
            }
            Text(text)
                .font(.footnote.weight(.medium))
                .foregroundStyle(color)
                .lineLimit(1)
        }
    }

    static func forVisit(_ status: VisitStatus) -> StatusIndicatorLabel {
        switch status {
        case .notStarted:
            return StatusIndicatorLabel(text: "Scheduled", color: ReonicTheme.Colors.textSecondary, systemImage: "clock")
        case .inProgress:
            return StatusIndicatorLabel(text: "In Progress", color: ReonicTheme.Colors.primaryBlue, systemImage: "circle.lefthalf.filled")
        case .needsFollowUp:
            return StatusIndicatorLabel(text: "Needs Attention", color: ReonicTheme.Colors.warning, systemImage: "exclamationmark.triangle.fill")
        case .submitted:
            return StatusIndicatorLabel(text: "Submitted", color: ReonicTheme.Colors.success, systemImage: "checkmark.circle.fill")
        case .forcePassed:
            return StatusIndicatorLabel(text: "Submitted w/ Note", color: ReonicTheme.Colors.warning, systemImage: "checkmark.shield.fill")
        }
    }

    static func forSeverity(_ severity: FlagSeverity) -> StatusIndicatorLabel {
        switch severity {
        case .critical:
            return StatusIndicatorLabel(text: "Safety Check", color: ReonicTheme.Colors.danger, systemImage: "exclamationmark.octagon.fill")
        case .warning:
            return StatusIndicatorLabel(text: "Needs Check", color: ReonicTheme.Colors.warning, systemImage: "exclamationmark.triangle.fill")
        case .info:
            return StatusIndicatorLabel(text: "Note", color: ReonicTheme.Colors.primaryBlue, systemImage: "info.circle.fill")
        }
    }
}

// MARK: - Compact Job Scope Dots Row (Clean Typographic Replacement for Colored Pills)

struct JobScopeLine: View {
    let jobTypes: [JobType]

    var body: some View {
        HStack(spacing: 6) {
            HStack(spacing: 3) {
                ForEach(jobTypes) { type in
                    Circle()
                        .fill(ReonicTheme.DomainColors.dot(for: type))
                        .frame(width: 7, height: 7)
                }
            }
            Text(jobTypes.map(\.displayName).joined(separator: " · "))
                .font(.subheadline)
                .foregroundStyle(ReonicTheme.Colors.textSecondary)
                .lineLimit(1)
        }
    }
}

// MARK: - Authenticated Remote Photo Loader (Bearer Token + NSCache)

private final class AuthenticatedImageMemoryCache: @unchecked Sendable {
    static let shared = AuthenticatedImageMemoryCache()
    private let cache = NSCache<NSString, UIImage>()

    func image(for key: String) -> UIImage? {
        cache.object(forKey: key as NSString)
    }

    func set(_ image: UIImage, for key: String) {
        cache.setObject(image, forKey: key as NSString)
    }
}

struct AuthedRemoteImage: View {
    let visitId: String
    let photoId: String
    let apiClient: APIClient?
    var contentMode: ContentMode = .fill

    @State private var loadedImage: UIImage?
    @State private var isLoading = false
    @State private var failed = false

    private var cacheKey: String { "\(visitId)::\(photoId)" }

    var body: some View {
        Group {
            if let loadedImage {
                Image(uiImage: loadedImage)
                    .resizable()
                    .aspectRatio(contentMode: contentMode)
            } else if isLoading {
                ZStack {
                    Color(UIColor.tertiarySystemFill)
                    ProgressView()
                }
            } else if failed {
                ZStack {
                    Color(UIColor.tertiarySystemFill)
                    Image(systemName: "photo")
                        .font(.title3)
                        .foregroundStyle(ReonicTheme.Colors.textTertiary)
                }
            } else {
                Color(UIColor.tertiarySystemFill)
            }
        }
        .task(id: cacheKey) {
            await loadIfNeeded()
        }
    }

    private func loadIfNeeded() async {
        if let cached = AuthenticatedImageMemoryCache.shared.image(for: cacheKey) {
            loadedImage = cached
            return
        }
        guard let apiClient else {
            failed = true
            return
        }
        isLoading = true
        failed = false
        defer { isLoading = false }
        do {
            let baseURL = await apiClient.currentBaseURL()
            let url = APIEndpoints.photoBytes(baseURL: baseURL, visitId: visitId, photoId: photoId)
            let data = try await apiClient.fetchAuthenticatedData(url)
            if let image = UIImage(data: data) {
                AuthenticatedImageMemoryCache.shared.set(image, for: cacheKey)
                loadedImage = image
            } else {
                failed = true
            }
        } catch {
            failed = true
        }
    }
}

// MARK: - Async Local File Image (Off-Main-Thread Decoding)

struct LocalPhotoImage: View {
    let url: URL
    var contentMode: ContentMode = .fill

    @State private var image: UIImage?

    var body: some View {
        Group {
            if let image {
                Image(uiImage: image)
                    .resizable()
                    .aspectRatio(contentMode: contentMode)
            } else {
                ZStack {
                    Color(UIColor.tertiarySystemFill)
                    Image(systemName: "photo")
                        .foregroundStyle(ReonicTheme.Colors.textTertiary)
                }
            }
        }
        .task(id: url) {
            let path = url.path
            let decoded: UIImage? = await Task.detached(priority: .userInitiated) {
                guard let data = try? Data(contentsOf: URL(fileURLWithPath: path)) else { return nil }
                return UIImage(data: data)
            }.value
            image = decoded
        }
    }
}

// MARK: - Duration Formatting Helper

enum TimeDisplay {
    static func formatDuration(_ seconds: TimeInterval) -> String {
        let total = max(0, Int(seconds.rounded()))
        let mins = total / 60
        let secs = total % 60
        return String(format: "%02d:%02d", mins, secs)
    }
}
