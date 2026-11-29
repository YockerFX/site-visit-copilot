import SwiftUI
import UIKit

/// Native iOS 18 design tokens for Reonic Site Visit Copilot.
/// Uses semantic system backgrounds, Dynamic Type text styles, and a single
/// calm Reonic Indigo accent (#374BE6) with semantic status colors.
enum ReonicTheme {
    enum Colors {
        // Semantic iOS Surfaces
        static let canvas = Color(UIColor.systemGroupedBackground)
        static let card = Color(UIColor.secondarySystemGroupedBackground)
        static let fill = Color(UIColor.tertiarySystemFill)
        static let border = Color(UIColor.separator).opacity(0.35)
        static let tabBar = Color(UIColor.secondarySystemBackground)
        static let checkboxBorder = Color(UIColor.tertiaryLabel)

        // Primary Brand Accent (Reonic Indigo)
        static let primaryBlue = Color.dynamic(0x374BE6, 0x7B87F2)
        static let primaryBluePressed = Color.dynamic(0x2A3AC4, 0x6270E8)
        static let accentIndigo = Color.dynamic(0x374BE6, 0x7B87F2)
        static let accentIndigoTint = Color.dynamic(0xEEF0FD, 0x232852)
        static let tabSelected = Color.dynamic(0xEEF0FD, 0x232852)
        static let eventFill = Color.dynamic(0xE8EBFC, 0x262C5A)
        static let fabBlue = Color.dynamic(0x374BE6, 0x7B87F2)

        // Domain & Category Accents
        static let navy = Color.dynamic(0x0F1C4D, 0xF5F7FF)
        static let ink = Color(UIColor.label)
        static let solarYellow = Color(hex: 0xEAB308)
        static let heatloadOrange = Color(hex: 0xEA580C)
        static let travelBlue = Color(hex: 0x2563EB)

        // Semantic Typography
        static let textPrimary = Color(UIColor.label)
        static let textSecondary = Color(UIColor.secondaryLabel)
        static let textTertiary = Color(UIColor.tertiaryLabel)

        // Semantic Status
        static let success = Color(UIColor.systemGreen)
        static let successTint = Color(UIColor.systemGreen).opacity(0.12)
        static let warning = Color(UIColor.systemOrange)
        static let warningTint = Color(UIColor.systemOrange).opacity(0.12)
        static let danger = Color(UIColor.systemRed)
        static let dangerTint = Color(UIColor.systemRed).opacity(0.12)
        static let nowRed = Color(UIColor.systemRed)
        static let neutralTint = Color(UIColor.tertiarySystemFill)

        // Category hues for ReonicCategoryBadge. Soft tint behind dark text (light mode) or light text (dark mode).
        // Never a status colour: severity keeps success / warning / danger above.
        static let categoryElectricalTint = ReonicTheme.CategoryPalette.electrical.tint
        static let categoryElectricalForeground = ReonicTheme.CategoryPalette.electrical.foreground
        static let categoryHeatingTint = ReonicTheme.CategoryPalette.heating.tint
        static let categoryHeatingForeground = ReonicTheme.CategoryPalette.heating.foreground
        static let categorySolarTint = ReonicTheme.CategoryPalette.solar.tint
        static let categorySolarForeground = ReonicTheme.CategoryPalette.solar.foreground
        static let categoryStorageTint = ReonicTheme.CategoryPalette.storage.tint
        static let categoryStorageForeground = ReonicTheme.CategoryPalette.storage.foreground
        static let categorySafetyTint = ReonicTheme.CategoryPalette.safety.tint
        static let categorySafetyForeground = ReonicTheme.CategoryPalette.safety.foreground
        static let categoryGeneralTint = ReonicTheme.CategoryPalette.general.tint
        static let categoryGeneralForeground = ReonicTheme.CategoryPalette.general.foreground
    }

    /// Raw hex values behind the category colours, kept as numbers so unit tests can check text contrast.
    enum CategoryPalette {
        struct Swatch {
            let lightHue: UInt
            let lightText: UInt
            let darkHue: UInt
            let darkText: UInt

            var tint: Color {
                Color.dynamicTint(
                    light: lightHue, lightOpacity: ReonicTheme.CategoryTint.lightOpacity,
                    dark: darkHue, darkOpacity: ReonicTheme.CategoryTint.darkOpacity
                )
            }

            var foreground: Color { Color.dynamic(lightText, darkText) }
        }

        static let electrical = Swatch(lightHue: 0xF59E0B, lightText: 0x78350F, darkHue: 0xF59E0B, darkText: 0xFCD34D)
        static let heating = Swatch(lightHue: 0xD9622B, lightText: 0x7C2D12, darkHue: 0xD9622B, darkText: 0xFDBA74)
        static let solar = Swatch(lightHue: 0x53BDEB, lightText: 0x0C4A6E, darkHue: 0x53BDEB, darkText: 0x7DD3FC)
        static let storage = Swatch(lightHue: 0x10B981, lightText: 0x065F46, darkHue: 0x10B981, darkText: 0x6EE7B7)
        static let safety = Swatch(lightHue: 0xE5533F, lightText: 0x8F2A1C, darkHue: 0xE5533F, darkText: 0xFCA5A5)
        static let general = Swatch(lightHue: 0x71717A, lightText: 0x3F3F46, darkHue: 0x71717A, darkText: 0xD4D4D8)
    }

    enum CategoryTint {
        /// Share of the hue drawn over the surface behind a badge (about 12% in light mode).
        static let lightOpacity: Double = 0.12
        static let darkOpacity: Double = 0.22
    }

    enum DomainColors {
        static let solarTint = Color.dynamic(0xFEF9E7, 0x382F14)
        static let solarForeground = Color.dynamic(0x9A6700, 0xFACC15)
        static let batteryTint = Color.dynamic(0xECFDF3, 0x163522)
        static let batteryForeground = Color.dynamic(0x15803D, 0x4ADE80)
        static let electricalTint = Color.dynamic(0xEEF0FD, 0x232852)
        static let electricalForeground = Color.dynamic(0x374BE6, 0x99A3FA)
        static let heatPumpTint = Color.dynamic(0xFFF3EC, 0x402114)
        static let heatPumpForeground = Color.dynamic(0xC2410C, 0xFB923C)

        static func dot(for jobType: JobType) -> Color {
            switch jobType {
            case .pv: return Colors.solarYellow
            case .battery: return Colors.success
            case .wallbox: return Colors.travelBlue
            case .heatPump: return Colors.heatloadOrange
            }
        }

        static func tint(for jobType: JobType) -> Color {
            switch jobType {
            case .pv: return solarTint
            case .battery: return batteryTint
            case .wallbox: return electricalTint
            case .heatPump: return heatPumpTint
            }
        }

        static func foreground(for jobType: JobType) -> Color {
            switch jobType {
            case .pv: return solarForeground
            case .battery: return batteryForeground
            case .wallbox: return electricalForeground
            case .heatPump: return heatPumpForeground
            }
        }
    }

    /// True Dynamic Type text styles so typography scales cleanly with iOS Accessibility settings.
    enum Typography {
        static let largeTitle: Font = .largeTitle.weight(.bold)
        static let title: Font = .title2.weight(.bold)
        static let section: Font = .title3.weight(.semibold)
        static let headline: Font = .headline
        static let body: Font = .body
        static let subhead: Font = .subheadline
        static let footnote: Font = .footnote
        static let caption: Font = .caption.weight(.medium)
    }

    enum Metrics {
        static let minButtonHeight: CGFloat = 50
        static let primaryCTAHeight: CGFloat = 52
        static let buttonCornerRadius: CGFloat = 12
        static let cardCornerRadius: CGFloat = 14
        static let cardPadding: CGFloat = 16
        static let sectionSpacing: CGFloat = 20
        static let accentStripeWidth: CGFloat = 3
    }
}

extension Color {
    init(hex: UInt, alpha: Double = 1.0) {
        let red = Double((hex >> 16) & 0xFF) / 255.0
        let green = Double((hex >> 8) & 0xFF) / 255.0
        let blue = Double(hex & 0xFF) / 255.0
        self.init(.sRGB, red: red, green: green, blue: blue, opacity: alpha)
    }

    /// Same hue per appearance, with its own opacity (a tint that stays soft on both light and dark surfaces).
    static func dynamicTint(light: UInt, lightOpacity: Double, dark: UInt, darkOpacity: Double) -> Color {
        Color(UIColor { traits in
            traits.userInterfaceStyle == .dark
                ? UIColor(Color(hex: dark, alpha: darkOpacity))
                : UIColor(Color(hex: light, alpha: lightOpacity))
        })
    }

    static func dynamic(_ light: UInt, _ dark: UInt) -> Color {
        Color(UIColor { traits in
            traits.userInterfaceStyle == .dark
                ? UIColor(Color(hex: dark))
                : UIColor(Color(hex: light))
        })
    }
}
