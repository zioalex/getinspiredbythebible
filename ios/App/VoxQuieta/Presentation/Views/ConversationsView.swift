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
            List {
                ForEach(model.items) { item in
                    Button {
                        onSelect(item.id)
                        dismiss()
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
                    .listRowBackground(Theme.surface)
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
