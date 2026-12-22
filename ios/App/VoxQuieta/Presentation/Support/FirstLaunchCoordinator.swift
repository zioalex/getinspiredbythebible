import Foundation
import Observation

/// Decides once per cold start which first-launch sheet shows (About intro or What's New, never
/// both) and tracks the tour replay request. Owned by `AppEnvironment` so a language switch, which
/// rebuilds the view tree, does not show a sheet again. BITB-444.
@MainActor
@Observable
final class FirstLaunchCoordinator {
    private(set) var showAboutIntro: Bool
    private(set) var showWhatsNew: Bool
    /// The notes behind the What's New sheet; nil when this build has none.
    let whatsNew: WhatsNewEntry?
    /// True after "Show app tour again" until the tour has run.
    private(set) var tourReplayRequested = false

    @ObservationIgnored private let preferences: AppPreferences

    init(preferences: AppPreferences, whatsNew: WhatsNewEntry?) {
        self.preferences = preferences
        self.whatsNew = whatsNew
        let decision = LaunchModals.resolve(
            aboutIntroSeen: preferences.aboutIntroSeen,
            storedNotesVersion: preferences.lastSeenWhatsNewVersion,
            currentNotesVersion: whatsNew?.version,
            hasNotes: whatsNew != nil
        )
        self.showAboutIntro = decision.showAboutIntro
        self.showWhatsNew = decision.showWhatsNew
        // Recorded at launch (like Android), so a process death while the sheet is up does not
        // show it again.
        if decision.markNotesVersionSeen, let version = whatsNew?.version {
            preferences.markWhatsNewSeen(version: version)
        }
    }

    /// An intro or What's New sheet is on screen; the tour waits for it.
    var isModalShowing: Bool { showAboutIntro || showWhatsNew }

    /// Marks the intro seen only on dismissal (button or swipe), not at launch, so a process death
    /// before the user acts shows it again.
    func dismissAboutIntro() {
        guard showAboutIntro else { return }
        preferences.markAboutIntroSeen()
        showAboutIntro = false
    }

    func dismissWhatsNew() {
        showWhatsNew = false
    }

    func requestTourReplay() {
        preferences.resetTourSeen()
        tourReplayRequested = true
    }

    /// The tour was skipped or finished.
    func tourFinished() {
        preferences.markTourSeen()
        tourReplayRequested = false
    }
}
