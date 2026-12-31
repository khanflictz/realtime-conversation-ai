// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "speech",
    platforms: [.macOS(.v14)],
    dependencies: [
        // Pinned to one commit, so a build today and a build next year use the same code.
        .package(url: "https://github.com/FluidInference/FluidAudio.git", revision: "7e73ea3099706a21cf06e478c4440d1e9cdd0830")
    ],
    targets: [
        .executableTarget(
            name: "speech",
            dependencies: [.product(name: "FluidAudio", package: "FluidAudio")],
            swiftSettings: [.swiftLanguageMode(.v5)])
    ]
)
