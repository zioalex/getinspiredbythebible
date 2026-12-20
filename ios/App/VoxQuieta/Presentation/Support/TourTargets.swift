import CoreGraphics
import Observation
import SwiftUI

/// Where each tour target is on screen, in global (window) coordinates (BITB-444). The targets live
/// in the navigation toolbar and the input bar, far apart in the view tree, so each one reports its
/// frame here through `tourTarget(_:in:)`.
@MainActor
@Observable
final class TourTargets {
    // A frame is kept after its view goes away: a recreated view reports again, and a stale frame
    // is better than none (the overlay ignores frames that are off screen).
    private(set) var frames: [TourTarget: CGRect] = [:]

    func frame(for target: TourTarget) -> CGRect? {
        return frames[target]
    }

    func isKnown(_ target: TourTarget) -> Bool {
        guard let frame = frames[target] else { return false }
        return frame.width > 0 && frame.height > 0
    }

    /// Stores a frame; ignores a repeat so layout passes do not churn observers.
    func update(_ target: TourTarget, frame: CGRect) {
        if frames[target] == frame { return }
        frames[target] = frame
    }

    /// Forgets every frame (a layout change replaced the views that reported them).
    func clearAll() {
        if frames.isEmpty { return }
        frames = [:]
    }

    /// Forgets a target whose view is gone for good (the input bar replaced by the break banner).
    func clear(_ target: TourTarget) {
        if frames[target] == nil { return }
        frames[target] = nil
    }
}

extension View {
    /// Records this view's frame in global coordinates as a tour target.
    @MainActor
    func tourTarget(_ target: TourTarget, in store: TourTargets) -> some View {
        return background(
            GeometryReader { proxy in
                Color.clear
                    .onChange(of: proxy.frame(in: .global), initial: true) { _, frame in
                        store.update(target, frame: frame)
                    }
            }
        )
    }
}
