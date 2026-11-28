import SwiftUI

struct MainTabView: View {
    @State private var selectedTab: AppTab = .home

    var body: some View {
        TabView(selection: $selectedTab) {
            Tab(AppTab.home.title, systemImage: AppTab.home.systemImage, value: AppTab.home) {
                HomeView()
            }

            Tab(AppTab.schedule.title, systemImage: AppTab.schedule.systemImage, value: AppTab.schedule) {
                ScheduleView()
            }

            Tab(AppTab.settings.title, systemImage: AppTab.settings.systemImage, value: AppTab.settings) {
                TestPanelSettingsView()
            }
        }
        .tint(Color(red: 37 / 255, green: 99 / 255, blue: 235 / 255))
    }
}

#Preview {
    MainTabView()
}
