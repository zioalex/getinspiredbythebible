import XCTest
@testable import VoxQuieta

/// What the built app declares about devices and orientations (BITB-428). App Store Connect rejects
/// an iPad-capable build without all four iPad orientations, so this guards the generated plist
/// before an archive does.
final class InfoPlistTests: XCTestCase {
    private var info: [String: Any] {
        return Bundle(for: AppPreferences.self).infoDictionary ?? [:]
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

    func testSplitViewAndSlideOverAreNotOptedOut() {
        let requiresFullScreen = info["UIRequiresFullScreen"] as? Bool
        XCTAssertTrue(requiresFullScreen == nil || requiresFullScreen == false)
    }
}
