import SwiftUI

struct HomeView: View {
    var body: some View {
        NavigationStack {
            ContentUnavailableView(
                "Home",
                systemImage: "house",
                description: Text("Today's visits and quick actions will appear here.")
            )
            .navigationTitle("Home")
        }
    }
}

#Preview {
    HomeView()
}
