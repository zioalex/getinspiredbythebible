import SwiftUI

/// Saved conversations, readable offline, with swipe to delete and a new-chat action.
@MainActor
struct ConversationsView: View {
    @State private var model: ConversationsViewModel
    let onSelect: (String) -> Void
    let onNewChat: () -> Void
    @Environment(\.dismiss) private var dismiss

    init(model: ConversationsViewModel, onSelect: @escaping (String) -> Void, onNewChat: @escaping () -> Void) {
        _model = State(initialValue: model)
        self.onSelect = onSelect
        self.onNewChat = onNewChat
    }

    var body: some View {
        NavigationStack {
            List {
                ForEach(model.items) { item in
                    Button {
                        onSelect(item.id)
                        dismiss()
                    } label: {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(item.title)
                                .font(.body)
                                .foregroundStyle(.primary)
                                .lineLimit(2)
                            Text(item.updatedAt, format: .dateTime.month().day().hour().minute())
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                    .swipeActions(edge: .trailing) {
                        Button(role: .destructive) {
                            model.delete(id: item.id)
                        } label: {
                            Label(L10n.delete, systemImage: "trash")
                        }
                    }
                }
                .onDelete { offsets in
                    model.delete(at: offsets)
                }
            }
            .overlay {
                if model.items.isEmpty {
                    Text(L10n.conversationsEmpty)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                        .padding()
                }
            }
            .navigationTitle(L10n.conversationsTitle)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(L10n.done) { dismiss() }
                }
                ToolbarItem(placement: .primaryAction) {
                    Button {
                        onNewChat()
                        dismiss()
                    } label: {
                        Label(L10n.newChat, systemImage: "square.and.pencil")
                    }
                }
            }
            .onAppear { model.reload() }
        }
    }
}
