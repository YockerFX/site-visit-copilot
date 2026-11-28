import SwiftUI

struct TestPanelSettingsView: View {
    var body: some View {
        NavigationStack {
            ContentUnavailableView(
                "Test Panel",
                systemImage: "slider.horizontal.3",
                description: Text("Local configuration and test settings will be added here.")
            )
            .navigationTitle("Test Panel")
        }
    }
}

#Preview {
    TestPanelSettingsView()
}
