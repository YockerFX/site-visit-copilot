import SwiftUI

enum ReonicTheme {
    enum Colors {
        static let canvas = Color(hex: 0xF8F9FA)
        static let card = Color(hex: 0xFFFFFF)
        static let border = Color(hex: 0xE5E7EB)
        static let primaryBlue = Color(hex: 0x2563EB)
        static let primaryBluePressed = Color(hex: 0x1D4ED8)
        static let accentIndigo = Color(hex: 0x4338CA)
        static let accentIndigoTint = Color(hex: 0xEEF2FF)
        static let textPrimary = Color(hex: 0x111827)
        static let textSecondary = Color(hex: 0x6B7280)
        static let success = Color(hex: 0x16A34A)
        static let successTint = Color(hex: 0xDCFCE7)
        static let warning = Color(hex: 0xD97706)
        static let warningTint = Color(hex: 0xFEF3C7)
        static let danger = Color(hex: 0xDC2626)
        static let dangerTint = Color(hex: 0xFEE2E2)
        static let neutralTint = Color(hex: 0xF3F4F6)
    }

    enum DomainColors {
        static let solarTint = Color(hex: 0xFEF3C7)
        static let solarForeground = Color(hex: 0x92400E)
        static let batteryTint = Color(hex: 0xDCFCE7)
        static let batteryForeground = Color(hex: 0x166534)
        static let electricalTint = Color(hex: 0xDBEAFE)
        static let electricalForeground = Color(hex: 0x1E40AF)
        static let heatPumpTint = Color(hex: 0xFEE2E2)
        static let heatPumpForeground = Color(hex: 0x991B1B)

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

    enum Metrics {
        static let minButtonHeight: CGFloat = 60
        static let primaryCTAHeight: CGFloat = 64
        static let fieldButtonHeight: CGFloat = 76
        static let cardCornerRadius: CGFloat = 14
        static let cardPadding: CGFloat = 16
        static let accentStripeWidth: CGFloat = 4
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
