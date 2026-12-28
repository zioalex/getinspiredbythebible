import XCTest
@testable import VoxQuieta

/// What the built app declares about devices and orientations (BITB-428). App Store Connect rejects
/// an iPad-capable build without all four iPad orientations, so this guards the generated plist
/// before an archive does.
final class InfoPlistTests: XCTestCase {
    /// The plist file as built. `Bundle.infoDictionary` resolves `~ipad` keys for the device the
    /// test runs on, so it cannot show both declarations.
    private var info: [String: Any] {
        guard let url = Bundle(for: AppPreferences.self).url(forResource: "Info", withExtension: "plist"),
              let data = try? Data(contentsOf: url),
              let plist = try? PropertyListSerialization.propertyList(from: data, format: nil)
        else { return [:] }
        return plist as? [String: Any] ?? [:]
    }

    func testTheAppRunsOnIPhoneAndIPad() throws {
        let family = try XCTUnwrap(info["UIDeviceFamily"] as? [Int])
        XCTAssertTrue(family.contains(1))
        XCTAssertTrue(family.contains(2))
    }

    func testTheIPadSupportsAllFourOrientations() throws {
        let orientations = try XCTUnwrap(info["UISupportedInterfaceOrientations~ipad"] as? [String])
        XCTAssertEqual(Set(orientations), [
            "UIInterfaceOrientationPortrait",
            "UIInterfaceOrientationPortraitUpsideDown",
            "UIInterfaceOrientationLandscapeLeft",
            "UIInterfaceOrientationLandscapeRight",
        ])
    }

    func testTheIPhoneStaysPortraitOnly() throws {
        let orientations = try XCTUnwrap(info["UISupportedInterfaceOrientations"] as? [String])
        XCTAssertEqual(orientations, ["UIInterfaceOrientationPortrait"])
    }

    /// BITB-530: the version entered in App Store Connect.
    func testTheVersionIsAtLeastOne() throws {
        let version = try XCTUnwrap(info["CFBundleShortVersionString"] as? String)
        XCTAssertNotEqual(version.compare("1.0.0", options: .numeric), .orderedAscending, version)
    }

    func testSplitViewAndSlideOverAreNotOptedOut() {
        let requiresFullScreen = info["UIRequiresFullScreen"] as? Bool
        XCTAssertTrue(requiresFullScreen == nil || requiresFullScreen == false)
    }
}
