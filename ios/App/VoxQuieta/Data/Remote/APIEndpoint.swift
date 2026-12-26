import Foundation
import VoxQuietaCore

/// Every request the iOS client makes. Mirrors the Android `BibleApiService` methods the app uses.
enum APIEndpoint {
    case chatStream(ChatRequest)
    case chatFinalize(FinalizeRequest)
    case feedback(FeedbackRequest)
    case crisisResources(CrisisResourcesRequest)
    case churchSearch(ChurchSearchRequest)
    case contact(ContactRequest)
    case translations
    case config
    case chapter(book: String, chapter: Int, translation: String?, language: String?)

    var method: String {
        switch self {
        case .chatStream, .chatFinalize, .feedback, .crisisResources, .churchSearch, .contact:
            return "POST"
        case .translations, .config, .chapter:
            return "GET"
        }
    }

    /// Path below the base address, already percent-encoded, without a leading slash.
    var path: String {
        switch self {
        case .chatStream:
            return "api/v1/chat/stream"
        case .chatFinalize:
            return "api/v1/chat/finalize"
        case .feedback:
            return "api/v1/feedback"
        case .crisisResources:
            return "api/v1/crisis-resources"
        case .churchSearch:
            return "api/v1/church/search"
        case .contact:
            return "api/v1/feedback/contact"
        case .translations:
            return "api/v1/scripture/translations"
        case .config:
            // Served at the API root, not under api/v1.
            return "config"
        case .chapter(let book, let chapter, _, _):
            let encodedBook = book.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? book
            return "api/v1/scripture/chapter/\(encodedBook)/\(chapter)"
        }
    }

    var queryItems: [URLQueryItem] {
        switch self {
        case .chapter(_, _, let translation, let language):
            var items: [URLQueryItem] = []
            if let translation = translation, !translation.isEmpty {
                items.append(URLQueryItem(name: "translation", value: translation))
            }
            if let language = language, !language.isEmpty {
                items.append(URLQueryItem(name: "lang", value: language))
            }
            return items
        default:
            return []
        }
    }

    /// A short fixed name for the diagnostic log: never the address, never any request content.
    var logName: String {
        switch self {
        case .chatStream:
            return "chat.stream"
        case .chatFinalize:
            return "chat.finalize"
        case .feedback:
            return "feedback"
        case .crisisResources:
            return "crisis.resources"
        case .churchSearch:
            return "church.search"
        case .contact:
            return "contact"
        case .translations:
            return "scripture.translations"
        case .config:
            return "config"
        case .chapter:
            return "scripture.chapter"
        }
    }

    var isStreaming: Bool {
        if case .chatStream = self { return true }
        return false
    }

    func urlRequest(baseURL: URL, userAgent: String, acceptLanguage: String?) throws -> URLRequest {
        guard var components = URLComponents(url: baseURL, resolvingAgainstBaseURL: false) else {
            throw APIError.invalidURL
        }
        var basePath = components.percentEncodedPath
        while basePath.hasSuffix("/") {
            basePath.removeLast()
        }
        components.percentEncodedPath = basePath + "/" + path
        let items = queryItems
        components.queryItems = items.isEmpty ? nil : items
        guard let url = components.url else {
            throw APIError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = method
        request.timeoutInterval = isStreaming ? 120 : 30
        request.setValue(userAgent, forHTTPHeaderField: "User-Agent")
        request.setValue(isStreaming ? "text/event-stream" : "application/json", forHTTPHeaderField: "Accept")
        if let language = acceptLanguage, !language.isEmpty {
            request.setValue(language, forHTTPHeaderField: "Accept-Language")
        }

        switch self {
        case .chatStream(let body):
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONEncoder().encode(body)
        case .chatFinalize(let body):
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONEncoder().encode(body)
        case .feedback(let body):
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONEncoder().encode(body)
        case .crisisResources(let body):
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONEncoder().encode(body)
        case .churchSearch(let body):
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONEncoder().encode(body)
        case .contact(let body):
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONEncoder().encode(body)
        case .translations, .config, .chapter:
            break
        }
        return request
    }
}
