import Foundation

/// Body of `POST /api/v1/church/search`. Mirrors Android `ChurchSearchRequestDto`; the server
/// accepts at most 200 characters, so a longer text is cut rather than rejected.
/// `scripts/test_ios_parity_contract.py` checks the key and the limit against `docs/parity/openapi.json`.
struct ChurchSearchRequest: Encodable, Equatable {
    static let maxLocationLength = 200

    var location: String

    init(location: String) {
        self.location = SupportText.clip(SupportText.trimmed(location), ChurchSearchRequest.maxLocationLength)
    }

    enum CodingKeys: String, CodingKey {
        case location
    }
}

/// One church from the search. Everything but the name is optional; blank values read as absent.
/// Mirrors Android `Church` / `ChurchDto`.
struct Church: Decodable, Equatable {
    var name: String
    var address: String?
    var city: String?
    var state: String?
    var country: String?
    var website: String?
    var phone: String?
    var email: String?

    init(
        name: String,
        address: String? = nil,
        city: String? = nil,
        state: String? = nil,
        country: String? = nil,
        website: String? = nil,
        phone: String? = nil,
        email: String? = nil
    ) {
        self.name = name
        self.address = SupportText.nonBlank(address)
        self.city = SupportText.nonBlank(city)
        self.state = SupportText.nonBlank(state)
        self.country = SupportText.nonBlank(country)
        self.website = SupportText.nonBlank(website)
        self.phone = SupportText.nonBlank(phone)
        self.email = SupportText.nonBlank(email)
    }

    enum CodingKeys: String, CodingKey {
        case name, address, city, state, country, website, phone, email
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        let rawName = try container.decode(String.self, forKey: .name)
        guard let cleanName = SupportText.nonBlank(rawName) else {
            throw DecodingError.dataCorruptedError(forKey: .name, in: container, debugDescription: "blank name")
        }
        self.init(
            name: cleanName,
            address: try? container.decodeIfPresent(String.self, forKey: .address),
            city: try? container.decodeIfPresent(String.self, forKey: .city),
            state: try? container.decodeIfPresent(String.self, forKey: .state),
            country: try? container.decodeIfPresent(String.self, forKey: .country),
            website: try? container.decodeIfPresent(String.self, forKey: .website),
            phone: try? container.decodeIfPresent(String.self, forKey: .phone),
            email: try? container.decodeIfPresent(String.self, forKey: .email)
        )
    }

    /// "Rome, Italy" or just "Rome": city, state and country joined, blanks left out.
    var locationLine: String {
        return [city, state, country].compactMap { $0 }.joined(separator: ", ")
    }
}

/// `POST /api/v1/church/search` response. A church entry without a name is dropped, never the
/// whole list.
struct ChurchSearchResponse: Decodable, Equatable {
    var churches: [Church]
    var total: Int
    var location: String

    init(churches: [Church], total: Int? = nil, location: String = "") {
        self.churches = churches
        self.total = total ?? churches.count
        self.location = location
    }

    enum CodingKeys: String, CodingKey {
        case churches, total, location
    }

    private struct LossyChurch: Decodable {
        let value: Church?

        init(from decoder: Decoder) throws {
            value = try? Church(from: decoder)
        }
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        let boxes = (try? container.decode([LossyChurch].self, forKey: .churches)) ?? []
        let list = boxes.compactMap { $0.value }
        let reportedTotal: Int? = try? container.decodeIfPresent(Int.self, forKey: .total)
        let reportedLocation: String? = try? container.decodeIfPresent(String.self, forKey: .location)
        self.init(churches: list, total: reportedTotal, location: reportedLocation ?? "")
    }
}

/// Body of `POST /api/v1/feedback/contact`. Mirrors Android `ContactRequestDto` without the two
/// optional fields the server ignores or Android never fills (`user_agent`, `session_id`): the
/// device string is not sent at all. The server limit is 5000 characters.
struct ContactRequest: Encodable, Equatable {
    static let maxMessageLength = 5000

    var email: String
    var subject: String
    var message: String

    init(subject: ContactSubject, message: String, email: String) {
        self.subject = subject.rawValue
        self.message = SupportText.clip(SupportText.trimmed(message), ContactRequest.maxMessageLength)
        self.email = SupportText.trimmed(email)
    }

    enum CodingKeys: String, CodingKey {
        case email, subject, message
    }
}
