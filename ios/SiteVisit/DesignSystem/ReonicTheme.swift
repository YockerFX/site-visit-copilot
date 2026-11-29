import SwiftUI

/// Design tokens measured on reonic.com (Nov 2026). Monochrome first: colour is used only
/// for status meaning, always paired with an icon and a word. No shadows, no gradients.
enum ReonicTheme {
    enum Colors {
        // Surfaces
        static let canvas = Color(hex: 0xFDFDFB)
        static let card = Color(hex: 0xFFFFFF)
        static let border = Color(hex: 0xE4E4E7)
        static let secondarySurface = Color(hex: 0xF4F4F5)
        static let ring = Color(hex: 0xA1A1AA)

        // Ink and text
        static let ink = Color(hex: 0x1B1D20)
        static let onInk = Color(hex: 0xFDFDFB)
        static let textPrimary = Color(hex: 0x1B1D20)
        static let textBody = Color(hex: 0x3F3F46)
        /// Brand zinc-500 (#71717A) darkened so it stays >= 4.5:1 on #F4F4F5 as well as on white.
        static let textSecondary = Color(hex: 0x52525B)
        /// Chevrons and other meaningful glyphs that must hold 3:1 on white (zinc-500, 4.8:1).
        static let chevron = Color(hex: 0x71717A)

        // Status. Text-safe on white and on #F4F4F5 (>= 4.5:1). Never used alone to convey meaning.
        static let success = Color(hex: 0x047857)
        static let warning = Color(hex: 0xB45309)
        /// Brand destructive is #E5533F; this is the same hue darkened for 4.5:1 text contrast.
        static let danger = Color(hex: 0xC93B28)

        // Compatibility aliases for screens not yet reworked. They resolve to neutral
        // monochrome values, so legacy call sites inherit the brand without colour blocks.
        static let neutralTint = secondarySurface
        static let successTint = secondarySurface
        static let warningTint = secondarySurface
        static let dangerTint = secondarySurface
        static let primaryBlue = ink
        static let primaryBluePressed = Color(hex: 0x33363B)
        static let accentIndigo = textBody
        static let accentIndigoTint = secondarySurface

        // Category hues. Subtle tinted badges only (see ReonicCategoryBadge); never a status colour.
        // Each hue is drawn at `CategoryTint.backgroundOpacity` behind the matching dark text colour.
        static let categoryElectrical = Color(hex: ReonicTheme.CategoryHex.electrical.hue)
        static let categoryElectricalText = Color(hex: ReonicTheme.CategoryHex.electrical.text)
        static let categoryHeating = Color(hex: ReonicTheme.CategoryHex.heating.hue)
        static let categoryHeatingText = Color(hex: ReonicTheme.CategoryHex.heating.text)
        static let categorySolar = Color(hex: ReonicTheme.CategoryHex.solar.hue)
        static let categorySolarText = Color(hex: ReonicTheme.CategoryHex.solar.text)
        static let categoryStorage = Color(hex: ReonicTheme.CategoryHex.storage.hue)
        static let categoryStorageText = Color(hex: ReonicTheme.CategoryHex.storage.text)
        static let categorySafety = Color(hex: ReonicTheme.CategoryHex.safety.hue)
        static let categorySafetyText = Color(hex: ReonicTheme.CategoryHex.safety.text)
        static let categoryGeneral = Color(hex: ReonicTheme.CategoryHex.general.hue)
        static let categoryGeneralText = Color(hex: ReonicTheme.CategoryHex.general.text)
    }

    /// Raw hex pairs (hue, dark text) for the category badges. Kept as numbers so tests can
    /// compute the contrast of the text against the tinted background.
    enum CategoryHex {
        typealias Pair = (hue: UInt, text: UInt)
        static let electrical: Pair = (0xF59E0B, 0x78350F)
        static let heating: Pair = (0xD9622B, 0x7C2D12)
        static let solar: Pair = (0x53BDEB, 0x0C4A6E)
        static let storage: Pair = (0x10B981, 0x065F46)
        static let safety: Pair = (0xE5533F, 0x8F2A1C)
        static let general: Pair = (0x71717A, 0x3F3F46)
    }

    enum CategoryTint {
        /// Share of the hue drawn over the surface behind a badge.
        static let backgroundOpacity: Double = 0.12
    }

    /// Spacing scale. Use these instead of ad-hoc numbers.
    enum Spacing {
        static let xxs: CGFloat = 4
        static let xs: CGFloat = 8
        static let sm: CGFloat = 12
        static let md: CGFloat = 16
        static let lg: CGFloat = 20
        static let xl: CGFloat = 24
        static let xxl: CGFloat = 32
    }

    enum Metrics {
        /// Apple HIG minimum hit area; secondary controls never go below this.
        static let minTouchTarget: CGFloat = 44
        /// Horizontal inset of every screen's content.
        static let screenMargin: CGFloat = 20
        /// Clearance so the last item stays above the floating tab bar.
        static let tabBarClearance: CGFloat = 40
        static let minButtonHeight: CGFloat = 60
        static let primaryCTAHeight: CGFloat = 64
        static let fieldButtonHeight: CGFloat = 76
        static let cardCornerRadius: CGFloat = 10
        static let cardPadding: CGFloat = 16
        static let borderWidth: CGFloat = 1
        static let accentStripeWidth: CGFloat = 4
    }

    /// SF Pro through system text styles, so every size follows Dynamic Type.
    enum Typography {
        static let display = Font.system(.largeTitle, design: .default, weight: .semibold)
        static let headline = Font.system(.title, design: .default, weight: .semibold)
        static let title = Font.system(.title3, design: .default, weight: .semibold)
        static let instruction = Font.system(.title3, design: .default, weight: .regular)
        static let body = Font.system(.body, design: .default, weight: .regular)
        static let bodyStrong = Font.system(.body, design: .default, weight: .semibold)
        static let button = Font.system(.title3, design: .default, weight: .semibold)
        static let label = Font.system(.subheadline, design: .default, weight: .semibold)
        static let caption = Font.system(.subheadline, design: .default, weight: .regular)
    }
}

extension Text {
    /// Semibold display headline with the slight negative tracking used on reonic.com.
    func reonicHeadline() -> Text {
        self.font(ReonicTheme.Typography.headline).tracking(-0.5)
    }

    func reonicDisplay() -> Text {
        self.font(ReonicTheme.Typography.display).tracking(-0.7)
    }

    func reonicTitle() -> Text {
        self.font(ReonicTheme.Typography.title).tracking(-0.3)
    }

    /// Small uppercase label such as "REQUIRED STEP".
    func reonicEyebrow() -> Text {
        self.font(ReonicTheme.Typography.label).tracking(0.6)
    }
}

extension Color {
    init(hex: UInt, alpha: Double = 1.0) {
        let red = Double((hex >> 16) & 0xFF) / 255.0
        let green = Double((hex >> 8) & 0xFF) / 255.0
        let blue = Double(hex & 0xFF) / 255.0
        self.init(.sRGB, red: red, green: green, blue: blue, opacity: alpha)
    }
}
