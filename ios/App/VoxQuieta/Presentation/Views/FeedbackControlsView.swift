import SwiftUI

/// Thumbs up / down under a finished assistant answer, with the rethink window, the optional
/// comment, the reason chips and the maintainer notice. All behaviour lives in `FeedbackViewModel`;
/// this view only draws it. Mirrors Android `FeedbackControls.kt`; strings are Android's.
@MainActor
struct FeedbackControlsView: View {
    @Bindable var model: FeedbackViewModel
    @FocusState private var commentFocused: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            thumbs
            if model.isPanelVisible {
                panel
            }
        }
    }

    private var thumbs: some View {
        HStack(spacing: 4) {
            thumbButton(.positive, filled: "hand.thumbsup.fill", plain: "hand.thumbsup", label: L10n.feedbackHelpful, tint: .accentColor)
            thumbButton(.negative, filled: "hand.thumbsdown.fill", plain: "hand.thumbsdown", label: L10n.feedbackNotHelpful, tint: .red)
            if model.isRecorded {
                Text(L10n.feedbackThanks)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
        }
    }

    private func thumbButton(_ rating: FeedbackRating, filled: String, plain: String, label: String, tint: Color) -> some View {
        let selected = model.selectedRating == rating
        return Button {
            model.tapThumb(rating)
        } label: {
            Image(systemName: selected ? filled : plain)
                .foregroundStyle(selected ? tint : Color.secondary)
                .frame(minWidth: 44, minHeight: 44)
        }
        .buttonStyle(.plain)
        .disabled(model.isRecorded || model.isSending)
        .accessibilityLabel(label)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private var panel: some View {
        VStack(alignment: .leading, spacing: 8) {
            if model.showsNegativeExtras {
                Label(L10n.feedbackMaintainerNotice, systemImage: "info.circle")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Text(L10n.feedbackReasonPrompt)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                reasonChips
            }
            TextField(L10n.feedbackCommentHint, text: $model.comment, axis: .vertical)
                .lineLimit(2...5)
                .textFieldStyle(.roundedBorder)
                .focused($commentFocused)
                .disabled(model.isSending)
                .onChange(of: commentFocused) { _, focused in
                    if focused {
                        model.openComment()
                    }
                }
            HStack(spacing: 8) {
                status
                Spacer(minLength: 0)
                Button(L10n.feedbackUndo) {
                    model.undo()
                }
                .disabled(model.isSending)
                Button(model.hasFailed ? L10n.feedbackRetry : L10n.feedbackSend) {
                    model.sendNow()
                }
                .buttonStyle(.borderedProminent)
                .disabled(model.isSending)
            }
            .font(.footnote)
        }
        .padding(10)
        .background(Color(.tertiarySystemBackground), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }

    @ViewBuilder
    private var status: some View {
        if let range = model.countdownRange, model.isCountingDown {
            ProgressView(timerInterval: range, countsDown: true, label: { EmptyView() }, currentValueLabel: { EmptyView() })
                .frame(maxWidth: 140)
                .accessibilityLabel(L10n.feedbackSending)
        } else if model.isSending {
            ProgressView()
                .accessibilityLabel(L10n.feedbackSending)
        } else if model.hasFailed {
            Text(L10n.feedbackFailed)
                .font(.caption)
                .foregroundStyle(.red)
        }
    }

    private var reasonChips: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(FeedbackReason.allCases) { reason in
                    let selected = model.reason == reason
                    Button {
                        model.toggleReason(reason)
                    } label: {
                        Text(reason.title)
                            .font(.caption)
                            .padding(.horizontal, 10)
                            .padding(.vertical, 6)
                            .background(
                                selected ? Color.accentColor.opacity(0.25) : Color(.secondarySystemBackground),
                                in: Capsule()
                            )
                    }
                    .buttonStyle(.plain)
                    .accessibilityAddTraits(selected ? .isSelected : [])
                }
            }
        }
    }
}
