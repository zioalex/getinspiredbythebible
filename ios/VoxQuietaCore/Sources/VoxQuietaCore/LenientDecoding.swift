import Foundation

/// Decodes one array element without letting a bad element fail the whole array.
struct LossyBox<T: Decodable>: Decodable {
    let value: T?

    init(from decoder: Decoder) throws {
        value = try? T(from: decoder)
    }
}

extension KeyedDecodingContainer {
    /// Returns the decoded value, or nil when the key is absent, null or of the wrong type.
    func lenient<T: Decodable>(_ type: T.Type, _ key: Key) -> T? {
        return try? decodeIfPresent(type, forKey: key)
    }

    /// Returns the decodable elements of an array, silently dropping bad ones.
    /// Returns nil when the key is absent, null or not an array.
    func lossyArray<T: Decodable>(_ type: T.Type, _ key: Key) -> [T]? {
        guard contains(key) else { return nil }
        guard let boxes = try? decode([LossyBox<T>].self, forKey: key) else { return nil }
        return boxes.compactMap { $0.value }
    }
}
