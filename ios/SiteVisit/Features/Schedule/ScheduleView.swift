import SwiftUI

struct ScheduleView: View {
    var body: some View {
        NavigationStack {
            ContentUnavailableView(
                "Schedule",
                systemImage: "calendar",
                description: Text("Upcoming site visits will appear here.")
            )
            .navigationTitle("Schedule")
        }
    }
}

#Preview {
    ScheduleView()
}
