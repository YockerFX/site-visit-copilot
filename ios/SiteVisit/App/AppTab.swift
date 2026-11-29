import Foundation

enum AppTab: String, CaseIterable, Identifiable {
    case home
    case schedule
    case settings

    var id: Self { self }

    var title: String {
        switch self {
        case .home:
            "Today"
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
        case .schedule:
            "calendar"
        case .settings:
            "gearshape"
        }
    }
}
