import Foundation
import Observation

@MainActor
@Observable
final class ConversationsViewModel {
    private(set) var items: [ConversationSummary] = []

    @ObservationIgnored private let store: any ConversationStoring

    init(store: any ConversationStoring) {
        self.store = store
    }

    func reload() {
        items = (try? store.conversations()) ?? []
    }

    func delete(id: String) {
        try? store.deleteConversation(id: id)
        reload()
    }

    func delete(at offsets: IndexSet) {
        let ids = offsets.compactMap { index in
            return items.indices.contains(index) ? items[index].id : nil
        }
        for id in ids {
            try? store.deleteConversation(id: id)
        }
        reload()
    }
}
