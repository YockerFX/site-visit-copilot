// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "CaptureAssist",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .library(name: "CaptureAssist", targets: ["CaptureAssist"])
    ],
    targets: [
        .target(name: "CaptureAssist"),
        .testTarget(name: "CaptureAssistTests", dependencies: ["CaptureAssist"])
    ]
)
