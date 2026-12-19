import SwiftUI

/// Title and caption of one tour step (Android `tour_step_n_title` / caption strings).
enum TourText {
    static func title(for target: TourTarget) -> String {
        switch target {
        case .history: return L10n.tourStep1Title
        case .bibleVersion: return L10n.tourStep2Title
        case .language: return L10n.tourStep3Title
        case .input: return L10n.tourStep4Title
        }
    }

    static func caption(for target: TourTarget) -> String {
        switch target {
        case .history: return L10n.tourStep1Body
        case .bibleVersion: return L10n.tourStep2Body
        case .language: return L10n.tourStep3Body
        case .input: return L10n.tourStep4Body
        }
    }
}

/// The first-launch spotlight tour (BITB-444): a dimmed full-screen layer with a rounded cutout
/// around the current target and one tooltip card next to it. Modal: taps on the dimmed layer do
/// nothing, VoiceOver is confined to the card and lands on its title. A target whose frame is
/// unknown or off screen still shows its card, centred and without a cutout.
@MainActor
struct SpotlightTourOverlay: View {
    @Binding var flow: TourFlow
    let targets: TourTargets
    /// Called once the tour is skipped or finished; the owner records `tourSeen` and removes it.
    let onFinish: () -> Void

    @Environment(\.layoutDirection) private var layoutDirection
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var contentHeight: CGFloat = 0
    @AccessibilityFocusState private var titleFocused: Bool

    var body: some View {
        // Geometry is absolute (global frames are physical), so the layer is laid out left to
        // right and the card content gets the real direction back below.
        GeometryReader { proxy in
            let size = proxy.size
            let origin = proxy.frame(in: .global).origin
            let raw = targets.frame(for: flow.step)
            let usable = TourPlacement.isUsable(raw, in: CGSize(width: size.width + origin.x, height: size.height + origin.y))
            let target: CGRect? = usable ? raw?.offsetBy(dx: -origin.x, dy: -origin.y) : nil
            let maxHeight = max(120, size.height - proxy.safeAreaInsets.top - proxy.safeAreaInsets.bottom - 2 * TourPlacement.margin)
            let cardHeight = min(contentHeight, maxHeight)
            let placement = TourPlacement.compute(
                target: target,
                container: size,
                cardHeight: cardHeight,
                topInset: proxy.safeAreaInsets.top,
                bottomInset: proxy.safeAreaInsets.bottom
            )
            ZStack(alignment: .topLeading) {
                scrim(size: size, hole: target)
                    .contentShape(Rectangle())
                    .onTapGesture {}
                    .accessibilityHidden(true)
                card(placement: placement, maxHeight: maxHeight)
                    .frame(width: placement.width)
                    .opacity(contentHeight > 0 ? 1 : 0)
                    .offset(x: placement.left, y: placement.top)
            }
            .frame(width: size.width, height: size.height, alignment: .topLeading)
        }
        .ignoresSafeArea()
        .environment(\.layoutDirection, .leftToRight)
        .accessibilityElement(children: .contain)
        .accessibilityAddTraits(.isModal)
        .accessibilityAction(.escape) { skip() }
        .task(id: flow.index) {
            // Move VoiceOver onto the new step's title once the card has been laid out.
            titleFocused = false
            try? await Task.sleep(nanoseconds: 150_000_000)
            titleFocused = true
        }
    }

    private func scrim(size: CGSize, hole: CGRect?) -> some View {
        return Path { path in
            path.addRect(CGRect(origin: .zero, size: size))
            if let hole = hole {
                let padded = hole.insetBy(dx: -TourPlacement.holePadding, dy: -TourPlacement.holePadding)
                path.addRoundedRect(
                    in: padded,
                    cornerSize: CGSize(width: TourPlacement.holeCornerRadius, height: TourPlacement.holeCornerRadius),
                    style: .continuous
                )
            }
        }
        .fill(Theme.surfaceVariant.opacity(0.92), style: FillStyle(eoFill: true))
        .animation(reduceMotion ? nil : .easeInOut(duration: 0.2), value: flow.index)
    }

    private func card(placement: TourCardPlacement, maxHeight: CGFloat) -> some View {
        let target = flow.step
        return ScrollView {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 4) {
                    ForEach(0..<flow.stepCount, id: \.self) { index in
                        Capsule()
                            .fill(index == flow.index ? Theme.primary : Theme.outlineVariant)
                            .frame(width: index == flow.index ? 20 : 8, height: 8)
                    }
                    .accessibilityHidden(true)
                    Spacer(minLength: 8)
                    Text(L10n.tourStepIndicator(flow.stepNumber, of: flow.stepCount))
                        .font(.caption)
                        .foregroundStyle(Theme.onSurfaceVariant)
                }
                Text(TourText.title(for: target))
                    .font(.headline)
                    .foregroundStyle(Theme.onSurface)
                    .accessibilityAddTraits(.isHeader)
                    .accessibilityFocused($titleFocused)
                Text(TourText.caption(for: target))
                    .font(.subheadline)
                    .foregroundStyle(Theme.onSurface)
                    .fixedSize(horizontal: false, vertical: true)
                HStack {
                    if !flow.isLastStep {
                        Button(L10n.tourSkip) { skip() }
                            .foregroundStyle(Theme.onSurfaceVariant)
                            .frame(minHeight: 48)
                    }
                    Spacer()
                    Button(flow.isLastStep ? L10n.done : L10n.tourNext) { advance() }
                        .buttonStyle(.borderedProminent)
                        .frame(minHeight: 48)
                }
            }
            .environment(\.layoutDirection, layoutDirection)
            .padding(16)
            .background(
                GeometryReader { inner in
                    Color.clear.preference(key: TourCardHeightKey.self, value: inner.size.height)
                }
            )
        }
        .scrollBounceBehavior(.basedOnSize)
        .frame(height: min(contentHeight, maxHeight))
        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        .overlay(alignment: placement.below ? .top : .bottom) {
            if let arrowX = placement.arrowX {
                TourArrow()
                    .fill(Theme.surface)
                    .frame(width: TourPlacement.arrowWidth, height: TourPlacement.arrowHeight)
                    .rotationEffect(placement.below ? .zero : .degrees(180))
                    .offset(
                        x: arrowX - placement.width / 2,
                        y: placement.below ? -TourPlacement.arrowHeight : TourPlacement.arrowHeight
                    )
                    .accessibilityHidden(true)
            }
        }
        .shadow(color: Color.black.opacity(0.2), radius: 8, y: 2)
        .onPreferenceChange(TourCardHeightKey.self) { contentHeight = $0 }
    }

    private func advance() {
        withAnimation(reduceMotion ? nil : .easeInOut(duration: 0.2)) {
            flow.next()
        }
        if flow.isFinished { onFinish() }
    }

    private func skip() {
        flow.skip()
        onFinish()
    }
}

private struct TourCardHeightKey: PreferenceKey {
    static let defaultValue: CGFloat = 0

    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) {
        value = max(value, nextValue())
    }
}

/// A small upward-pointing triangle; rotated for a card that sits above its target.
private struct TourArrow: Shape {
    func path(in rect: CGRect) -> Path {
        var path = Path()
        path.move(to: CGPoint(x: rect.minX, y: rect.maxY))
        path.addLine(to: CGPoint(x: rect.midX, y: rect.minY))
        path.addLine(to: CGPoint(x: rect.maxX, y: rect.maxY))
        path.closeSubpath()
        return path
    }
}
