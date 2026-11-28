import SwiftUI

struct MainTabView: View {
    @State private var selectedTab: AppTab = .home

    var body: some View {
        TabView(selection: $selectedTab) {
            HomeView()
                .tag(AppTab.home)
                .tabItem {
                    Label(AppTab.home.title, systemImage: AppTab.home.systemImage)
                }

            ScheduleView()
                .tag(AppTab.schedule)
                .tabItem {
                    Label(AppTab.schedule.title, systemImage: AppTab.schedule.systemImage)
                }

            TestPanelSettingsView()
                .tag(AppTab.settings)
                .tabItem {
                    Label(AppTab.settings.title, systemImage: AppTab.settings.systemImage)
                }
        }
    }
}

#Preview {
    MainTabView()
}
