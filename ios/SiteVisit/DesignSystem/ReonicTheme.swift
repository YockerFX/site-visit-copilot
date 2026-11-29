import SwiftUI
import UIKit

/// Reonic iOS brand tokens aligned with the Reonic iOS Brand Guide (v2.18).
/// Pure white canvas, 1 pt hairlines (#F0F0F2), single Indigo accent (#374BE6),
/// FAB blue (#1C71EF), and category dots.
enum ReonicTheme {
    enum Colors {
        // Surfaces & Neutrals
        static let canvas = Color.dynamic(0xFFFFFF, 0x1B1D20)
        static let card = Color.dynamic(0xFFFFFF, 0x2A2A2E)
        static let fill = Color.dynamic(0xF6F6F8, 0x303136)
        static let border = Color.dynamic(0xF0F0F2, 0x3F3F46)
        static let tabBar = Color.dynamic(0xFAFAFC, 0x232428)
        static let checkboxBorder = Color.dynamic(0xC9C9CF, 0x52525B)

        // Primary Interaction Accent (Reonic Indigo)
        static let primaryBlue = Color.dynamic(0x374BE6, 0x7B87F2)
        static let primaryBluePressed = Color(hex: 0x293AC4)
        static let accentIndigo = Color.dynamic(0x374BE6, 0x7B87F2)
        static let accentIndigoTint = Color.dynamic(0xE8E9FB, 0x2A2F5C)
        static let tabSelected = Color.dynamic(0xEDF0FF, 0x262C5A)
        static let eventFill = Color.dynamic(0xDDE1FC, 0x262C5A)
        static let fabBlue = Color(hex: 0x1C71EF)

        // Brand & Category Dots
        static let navy = Color(hex: 0x071B71)
        static let ink = Color.dynamic(0x071B71, 0xFDFDFB)
        static let solarYellow = Color(hex: 0xF2D473)
        static let heatloadOrange = Color(hex: 0xF54900)
        static let travelBlue = Color(hex: 0x1C71EF)

        // Typography
        static let textPrimary = Color.dynamic(0x111216, 0xFDFDFB)
        static let textSecondary = Color.dynamic(0x6B6B70, 0xA1A1AA)

        // Status
        static let success = Color(hex: 0x1EA34A)
        static let successTint = Color.dynamic(0xE8F7EE, 0x183824)
        static let warning = Color(hex: 0xD97706)
        static let warningTint = Color.dynamic(0xFEF3C7, 0x3F2E14)
        static let danger = Color(hex: 0xE43C29)
        static let dangerTint = Color.dynamic(0xFDECEB, 0x421D1A)
        static let nowRed = Color(hex: 0xE43C29)
        static let neutralTint = Color.dynamic(0xF6F6F8, 0x303136)
    }

    enum DomainColors {
        static let solarTint = Color.dynamic(0xFDF6DC, 0x3E3418)
        static let solarForeground = Color.dynamic(0x8A6300, 0xF2D473)
        static let batteryTint = Color.dynamic(0xE8F7EE, 0x183824)
        static let batteryForeground = Color.dynamic(0x157A37, 0x4ADE80)
        static let electricalTint = Color.dynamic(0xE8E9FB, 0x2A2F5C)
        static let electricalForeground = Color.dynamic(0x374BE6, 0x99A3FA)
        static let heatPumpTint = Color.dynamic(0xFFEDE6, 0x432014)
        static let heatPumpForeground = Color.dynamic(0xC93C00, 0xFB923C)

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

    enum Typography {
        static func sans(
            _ size: CGFloat,
            _ weight: Font.Weight = .regular,
            relativeTo style: Font.TextStyle = .body
        ) -> Font {
            .system(size: size, weight: weight, design: .default)
        }

        static let largeTitle = sans(34, .bold, relativeTo: .largeTitle)
        static let title = sans(28, .bold, relativeTo: .title)
        static let section = sans(20, .bold, relativeTo: .title3)
        static let headline = sans(17, .semibold, relativeTo: .headline)
        static let body = sans(17, .regular, relativeTo: .body)
        static let subhead = sans(15, .regular, relativeTo: .subheadline)
        static let caption = sans(12, .semibold, relativeTo: .caption)
    }

    enum Metrics {
        static let minButtonHeight: CGFloat = 52
        static let primaryCTAHeight: CGFloat = 56
        static let cardCornerRadius: CGFloat = 14
        static let chipCornerRadius: CGFloat = 6
        static let menuCornerRadius: CGFloat = 20
        static let cardPadding: CGFloat = 14
        static let accentStripeWidth: CGFloat = 4
        static let fabSize: CGFloat = 56
    }
}

extension Color {
    init(hex: UInt, alpha: Double = 1.0) {
        let red = Double((hex >> 16) & 0xFF) / 255.0
        let green = Double((hex >> 8) & 0xFF) / 255.0
        let blue = Double(hex & 0xFF) / 255.0
        self.init(.sRGB, red: red, green: green, blue: blue, opacity: alpha)
    }

    static func dynamic(_ light: UInt, _ dark: UInt) -> Color {
        Color(UIColor { traits in
            traits.userInterfaceStyle == .dark
                ? UIColor(Color(hex: dark))
                : UIColor(Color(hex: light))
        })
    }
}
