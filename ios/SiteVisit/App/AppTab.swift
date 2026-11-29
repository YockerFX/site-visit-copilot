import Foundation

enum AppTab: String, CaseIterable, Identifiable {
    case home
    case copilot
    case schedule
    case settings

    var id: Self { self }

    var title: String {
        switch self {
        case .home:
            "Home"
        case .copilot:
            "Voice AI"
        case .schedule:
            "Schedule"
        case .settings:
            "Settings"
        }
    }

    var systemImage: String {
        switch self {
        case .home:
            "house"
        case .copilot:
            "waveform.circle"
        case .schedule:
            "calendar"
        case .settings:
            "gearshape"
        }
    }
}
