import Foundation

public struct CrisisEmergency: Codable, Equatable, Sendable {
    public var number: String

    public init(number: String) {
        self.number = number
    }
}

/// One crisis line. Name and hours are already localized by the server.
public struct CrisisLine: Codable, Equatable, Sendable {
    public var name: String
    public var phone: String?
    public var sms: String?
    public var hours: String?
    public var url: String?
    public var verified: Bool

    public init(
        name: String,
        phone: String? = nil,
        sms: String? = nil,
        hours: String? = nil,
        url: String? = nil,
        verified: Bool = false
    ) {
        self.name = name
        self.phone = phone
        self.sms = sms
        self.hours = hours
        self.url = url
        self.verified = verified
    }

    enum CodingKeys: String, CodingKey {
        case name, phone, sms, hours, url, verified
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        name = try c.decode(String.self, forKey: .name)
        phone = c.lenient(String.self, .phone)
        sms = c.lenient(String.self, .sms)
        hours = c.lenient(String.self, .hours)
        url = c.lenient(String.self, .url)
        verified = c.lenient(Bool.self, .verified) ?? false
    }
}

/// Wire shape of the `crisis_resources` payload (BITB-255). Every field has a default so a
/// partially populated payload still renders. `internationalUrl` defaults to an empty string
/// here: the real value always comes from the server payload.
public struct CrisisResources: Codable, Equatable, Sendable {
    public var kind: String
    public var country: String?
    public var countrySource: String
    public var emergency: CrisisEmergency?
    public var lines: [CrisisLine]
    public var internationalUrl: String
    public var availableCountries: [String]

    public init(
        kind: String = "self_harm",
        country: String? = nil,
        countrySource: String = "none",
        emergency: CrisisEmergency? = nil,
        lines: [CrisisLine] = [],
        internationalUrl: String = "",
        availableCountries: [String] = []
    ) {
        self.kind = kind
        self.country = country
        self.countrySource = countrySource
        self.emergency = emergency
        self.lines = lines
        self.internationalUrl = internationalUrl
        self.availableCountries = availableCountries
    }

    enum CodingKeys: String, CodingKey {
        case kind, country, emergency, lines
        case countrySource = "country_source"
        case internationalUrl = "international_url"
        case availableCountries = "available_countries"
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        kind = c.lenient(String.self, .kind) ?? "self_harm"
        country = c.lenient(String.self, .country)
        countrySource = c.lenient(String.self, .countrySource) ?? "none"
        emergency = c.lenient(CrisisEmergency.self, .emergency)
        lines = c.lossyArray(CrisisLine.self, .lines) ?? []
        internationalUrl = c.lenient(String.self, .internationalUrl) ?? ""
        availableCountries = c.lossyArray(String.self, .availableCountries) ?? []
    }

    /// Local emergency number, nil when unknown.
    public var emergencyNumber: String? {
        return emergency?.number
    }
}
