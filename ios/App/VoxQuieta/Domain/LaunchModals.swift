import Foundation

/// Which first-launch sheet (if any) a cold start shows, and whether this launch records the
/// current What's New notes version as seen.
struct LaunchModalDecision: Equatable {
    let showAboutIntro: Bool
    let showWhatsNew: Bool
    let markNotesVersionSeen: Bool
}

/// The pure show-once rule for the About intro and What's New (BITB-444). Mirrors Android
/// `resolveLaunchModals` (MainActivity.kt): the intro comes first and never together with What's
/// New, What's New shows once per new notes version, and a release without notes shows nothing.
///
/// One deliberate difference: Android compares version codes and treats "no stored version" as a
/// fresh install (shows nothing, records the version on the SECOND launch). The iPhone app has no
/// real version yet, so it compares the version of the bundled notes and records it on the SAME
/// launch that shows the intro. A new user therefore never gets What's New right after the intro,
/// and the notes of that release are not shown at all.
enum LaunchModals {
    static func resolve(
        aboutIntroSeen: Bool,
        storedNotesVersion: String?,
        currentNotesVersion: String?,
        hasNotes: Bool
    ) -> LaunchModalDecision {
        let current = currentNotesVersion.flatMap { $0.isEmpty ? nil : $0 }
        let isNewVersion = current != nil && current != storedNotesVersion
        if !aboutIntroSeen {
            return LaunchModalDecision(showAboutIntro: true, showWhatsNew: false, markNotesVersionSeen: isNewVersion)
        }
        // A release without notes is not shown and not recorded, so a later release with notes
        // (stored version nil or older) still shows its sheet.
        return LaunchModalDecision(
            showAboutIntro: false,
            showWhatsNew: hasNotes && isNewVersion,
            markNotesVersionSeen: isNewVersion
        )
    }
}
