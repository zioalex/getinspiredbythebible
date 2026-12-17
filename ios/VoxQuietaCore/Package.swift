// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "VoxQuietaCore",
    platforms: [
        .iOS(.v17),
        .macOS(.v14),
    ],
    products: [
        .library(name: "VoxQuietaCore", targets: ["VoxQuietaCore"]),
    ],
    targets: [
        .target(name: "VoxQuietaCore"),
        .testTarget(
            name: "VoxQuietaCoreTests",
            dependencies: ["VoxQuietaCore"]
        ),
    ]
)
