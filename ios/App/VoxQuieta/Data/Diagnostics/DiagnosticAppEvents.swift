import Foundation
import UIKit

/// Logs the system events that change what is on screen (BITB-557): background and foreground,
/// memory warnings and the keyboard. Fixed names only. The observers live as long as the app.
@MainActor
enum DiagnosticAppEvents {
    static func start(log: DiagnosticLog, center: NotificationCenter = .default) {
        let events: [(Notification.Name, DiagnosticLevel, String)] = [
            (UIApplication.didEnterBackgroundNotification, .info, "entered background"),
            (UIApplication.willEnterForegroundNotification, .info, "entering foreground"),
            (UIApplication.didReceiveMemoryWarningNotification, .warning, "memory warning"),
            (UIResponder.keyboardDidShowNotification, .info, "keyboard shown"),
            (UIResponder.keyboardDidHideNotification, .info, "keyboard hidden"),
        ]
        for (name, level, message) in events {
            _ = center.addObserver(forName: name, object: nil, queue: nil) { _ in
                log.record(level, .app, message)
            }
        }
    }
}
