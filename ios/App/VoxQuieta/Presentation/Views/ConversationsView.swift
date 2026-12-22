import SwiftUI

/// Saved conversations, readable offline, with swipe to delete and a new-chat action. The
/// toolbar also holds the gear that opens Settings (the chat header has no settings button).
@MainActor
struct ConversationsView: View {
    @State private var model: ConversationsViewModel
    let onSelect: (String) -> Void
    let onNewChat: () -> Void
    let makeSettings: () -> SettingsView
    @State private var showSettings = false
    @Environment(\.dismiss) private var dismiss

    init(
        model: ConversationsViewModel,
        onSelect: @escaping (String) -> Void,
        onNewChat: @escaping () -> Void,
        makeSettings: @escaping () -> SettingsView
    ) {
        _model = State(initialValue: model)
        self.onSelect = onSelect
        self.onNewChat = onNewChat
        self.makeSettings = makeSettings
    }

    var body: some View {
        NavigationStack {
            ConversationList(
                model: model,
                selectedId: nil,
                onSelect: { id in
                    onSelect(id)
                    dismiss()
                }
            )
            .vqList()
            .navigationTitle(L10n.conversationsTitle)
            .navigationBarTitleDisplayMode(.inline)
            .vqNavigationBar()
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(L10n.done) { dismiss() }
                }
                ToolbarItem(placement: .primaryAction) {
                    Button { showSettings = true } label: {
                        Label(L10n.settings, systemImage: "gearshape")
                    }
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
        .vqScreen()
        .sheet(isPresented: $showSettings) {
            makeSettings()
        }
    }
}

/// The rows of the conversation list, shared by the history sheet and the iPad sidebar: swipe to
/// delete and the empty text. `selectedId` marks the open conversation (sidebar only).
@MainActor
struct ConversationList: View {
    let model: ConversationsViewModel
    let selectedId: String?
    let onSelect: (String) -> Void

    var body: some View {
        List {
            ForEach(model.items) { item in
                Button {
                    onSelect(item.id)
                } label: {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(item.title)
                            .font(.body)
                            .foregroundStyle(Theme.onBackground)
                            .lineLimit(2)
                        Text(item.updatedAt, format: .dateTime.month().day().hour().minute())
                            .font(.caption)
                            .foregroundStyle(Theme.onSurfaceVariant)
                    }
                    .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                    .contentShape(Rectangle())
                }
                .listRowBackground(item.id == selectedId ? Theme.primaryContainer : Theme.surface)
                .accessibilityAddTraits(item.id == selectedId ? .isSelected : [])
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
                    .foregroundStyle(Theme.onSurfaceVariant)
                    .multilineTextAlignment(.center)
                    .padding()
            }
        }
    }
}

/// The conversation list as the iPad's left pane (BITB-428): the same rows, with Settings and New
/// chat in the toolbar and no Done button. It belongs inside the pane's own `NavigationStack`.
@MainActor
struct ConversationsSidebar: View {
    let model: ConversationsViewModel
    let selectedId: String?
    let onSelect: (String) -> Void
    let onNewChat: () -> Void
    let onOpenSettings: () -> Void

    var body: some View {
        ConversationList(model: model, selectedId: selectedId, onSelect: onSelect)
            .vqList()
            .navigationTitle(L10n.conversationsTitle)
            .navigationBarTitleDisplayMode(.inline)
            .vqNavigationBar()
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button { onOpenSettings() } label: {
                        Label(L10n.settings, systemImage: "gearshape")
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { onNewChat() } label: {
                        Label(L10n.newChat, systemImage: "square.and.pencil")
                    }
                }
            }
            .onAppear { model.reload() }
    }
}
