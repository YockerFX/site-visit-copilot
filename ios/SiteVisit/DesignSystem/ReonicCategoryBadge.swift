import SwiftUI

/// The six category groups used for badges. Separate from severity (info, warning, critical),
/// which keeps its own solid colours so a critical flag stays unmistakable.
enum ReonicCategory: String, CaseIterable, Hashable, Sendable {
    case electrical
    case heating
    case solar
    case storage
    case safety
    case general

    var label: String {
        switch self {
        case .electrical: return "Electrical"
        case .heating: return "Heating"
        case .solar: return "Solar"
        case .storage: return "Storage"
        case .safety: return "Safety"
        case .general: return "General"
        }
    }

    var systemImage: String {
        switch self {
        case .electrical: return "bolt.fill"
        case .heating: return "flame.fill"
        case .solar: return "sun.max.fill"
        case .storage: return "battery.100.bolt"
        case .safety: return "exclamationmark.shield.fill"
        case .general: return "square.grid.2x2.fill"
        }
    }

    var hex: (hue: UInt, text: UInt) {
        switch self {
        case .electrical: return ReonicTheme.CategoryHex.electrical
        case .heating: return ReonicTheme.CategoryHex.heating
        case .solar: return ReonicTheme.CategoryHex.solar
        case .storage: return ReonicTheme.CategoryHex.storage
        case .safety: return ReonicTheme.CategoryHex.safety
        case .general: return ReonicTheme.CategoryHex.general
        }
    }

    var background: Color {
        Color(hex: hex.hue, alpha: ReonicTheme.CategoryTint.backgroundOpacity)
    }

    var foreground: Color {
        Color(hex: hex.text)
    }

    // MARK: - Mapping from the app's own concepts

    init(equipment: EquipmentCategory) {
        switch equipment {
        case .meterCabinet, .mainFuseLabel, .houseConnectionBox:
            self = .electrical
        case .heaterNameplate, .heatingSystem, .heatPump, .outdoorUnitLocation:
            self = .heating
        case .roofOverview, .roofCloseUp:
            self = .solar
        case .other:
            self = .general
        }
    }

    init(jobType: JobType) {
        switch jobType {
        case .pv: self = .solar
        case .heatPump: self = .heating
        case .battery: self = .storage
        case .wallbox: self = .electrical
        }
    }

    /// Best guess for free text such as a watch-out title. Returns nil when nothing matches, so
    /// callers can leave the badge out instead of showing a vague "General".
    static func infer(from text: String) -> ReonicCategory? {
        let lower = text.lowercased()
        let rules: [(ReonicCategory, [String])] = [
            (.safety, ["asbestos", "hazard", "unsafe", "danger"]),
            (.storage, ["battery", "storage"]),
            (.electrical, ["meter", "fuse", "electrical", "panel", "cabinet", "wallbox", "surge", "house connection"]),
            (.heating, ["heat", "boiler", "radiator", "nameplate", "hot water", "outdoor unit"]),
            (.solar, ["roof", "solar", "pv", "module"])
        ]
        for (category, words) in rules where words.contains(where: { lower.contains($0) }) {
            return category
        }
        return nil
    }
}

/// Contrast helper (WCAG relative luminance) so the badge colours can be checked in tests.
enum ReonicContrast {
    private static func channel(_ value: UInt) -> Double {
        let c = Double(value & 0xFF) / 255.0
        return c <= 0.03928 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4)
    }

    static func luminance(hex: UInt) -> Double {
        0.2126 * channel(hex >> 16) + 0.7152 * channel(hex >> 8) + 0.0722 * channel(hex)
    }

    /// Mixes `hue` at `opacity` over `surface`, per channel, and returns the opaque hex.
    static func blend(hue: UInt, opacity: Double, over surface: UInt) -> UInt {
        func mix(_ shift: UInt) -> UInt {
            let top = Double((hue >> shift) & 0xFF)
            let bottom = Double((surface >> shift) & 0xFF)
            return UInt((top * opacity + bottom * (1 - opacity)).rounded())
        }
        return (mix(16) << 16) | (mix(8) << 8) | mix(0)
    }

    static func ratio(_ first: UInt, _ second: UInt) -> Double {
        let a = luminance(hex: first)
        let b = luminance(hex: second)
        return (max(a, b) + 0.05) / (min(a, b) + 0.05)
    }
}

/// Small tinted capsule: icon plus label, never colour alone. Used for equipment and scope categories.
struct ReonicCategoryBadge: View {
    let category: ReonicCategory
    var title: String?
    var systemImage: String?

    init(_ category: ReonicCategory, title: String? = nil, systemImage: String? = nil) {
        self.category = category
        self.title = title
        self.systemImage = systemImage
    }

    init(equipment: EquipmentCategory) {
        self.init(ReonicCategory(equipment: equipment), title: equipment.displayName)
    }

    init(jobType: JobType) {
        self.init(ReonicCategory(jobType: jobType), title: jobType.displayName, systemImage: jobType.systemImage)
    }

    private var text: String { title ?? category.label }

    var body: some View {
        HStack(spacing: 5) {
            Image(systemName: systemImage ?? category.systemImage)
                .font(.footnote.weight(.semibold))
                .accessibilityHidden(true)
            Text(text)
                .font(.footnote.weight(.semibold))
                .lineLimit(1)
        }
        .foregroundStyle(category.foreground)
        .padding(.horizontal, 10)
        .padding(.vertical, 5)
        .background(Capsule().fill(category.background))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(text)
    }
}

/// Up to `maxVisible` badges, then a neutral "+N" capsule.
struct ReonicBadgeRow: View {
    let items: [ReonicBadgeItem]
    var maxVisible: Int = 3

    var body: some View {
        let split = ReonicBadgeItem.split(items, maxVisible: maxVisible)
        FlowWrapLayout(spacing: ReonicTheme.Spacing.xs) {
            ForEach(split.visible) { item in
                ReonicCategoryBadge(item.category, title: item.title, systemImage: item.systemImage)
            }
            if split.hiddenCount > 0 {
                Text("+\(split.hiddenCount)")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(ReonicTheme.Colors.textBody)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(Capsule().fill(ReonicTheme.Colors.secondarySurface))
                    .accessibilityLabel("\(split.hiddenCount) more")
            }
        }
    }
}

struct ReonicBadgeItem: Identifiable, Equatable {
    let category: ReonicCategory
    let title: String
    let systemImage: String?
    var id: String { "\(category.rawValue)-\(title)" }

    init(category: ReonicCategory, title: String, systemImage: String? = nil) {
        self.category = category
        self.title = title
        self.systemImage = systemImage
    }

    init(jobType: JobType) {
        self.init(category: ReonicCategory(jobType: jobType), title: jobType.displayName, systemImage: jobType.systemImage)
    }

    static func split(_ items: [ReonicBadgeItem], maxVisible: Int) -> (visible: [ReonicBadgeItem], hiddenCount: Int) {
        let limit = max(0, maxVisible)
        guard items.count > limit else { return (items, 0) }
        return (Array(items.prefix(limit)), items.count - limit)
    }
}
