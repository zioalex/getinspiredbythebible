import Foundation
import VoxQuietaCore

/// Everything the crisis card shows, worked out as plain data so it can be tested in every
/// language without a view. Mirrors the layout rules of Android `CrisisResourcesCard.kt`:
/// the server payload is already localized (line names, hours); the fixed text comes from `L10n`.
struct CrisisCardModel: Equatable {
    /// One tappable contact: a label, a VoiceOver label and where it goes.
    struct Action: Equatable {
        var label: String
        var accessibilityLabel: String
        var url: URL
    }

    struct LineRow: Equatable {
        var name: String
        var hours: String?
        var call: Action?
        var text: Action?
        var web: Action?
    }

    struct Country: Equatable, Identifiable {
        var code: String
        var name: String
        var id: String { code }
    }

    var heading: String
    /// The local emergency number as a Call button; nil when the server has no number.
    var emergency: Action?
    /// Shown instead of `emergency` when the country is unknown: dials the fallback number.
    var fallbackHint: Action?
    var lines: [LineRow]
    /// "More helplines worldwide"; nil when the payload carries no usable web address.
    var international: Action?
    /// Title of the country-picker button; nil when the server lists no other countries.
    var countryButtonTitle: String?
    var countries: [Country]
    /// "We'll use X numbers from your next message." while a pick is not yet in the card.
    var pendingNote: String?

    init(resources: CrisisResources, chosenCountry: String? = nil, languageCode: String) {
        heading = L10n.crisisHeading

        let number = resources.emergencyNumber?.trimmingCharacters(in: .whitespacesAndNewlines)
        if let number = number, !number.isEmpty, let url = CrisisContact.telURL(number) {
            emergency = Action(
                label: "\(L10n.crisisEmergencyLabel): \(number)",
                accessibilityLabel: L10n.crisisEmergencyAria(number),
                url: url
            )
            fallbackHint = nil
        } else {
            emergency = nil
            let fallback = CrisisContact.fallbackEmergencyNumber
            if let url = CrisisContact.telURL(fallback) {
                let hint = L10n.crisisLocalEmergencyHint(fallback)
                fallbackHint = Action(label: hint, accessibilityLabel: hint, url: url)
            } else {
                fallbackHint = nil
            }
        }

        lines = resources.lines.map { line in
            var call: Action?
            if let phone = CrisisCardModel.present(line.phone), let url = CrisisContact.telURL(phone) {
                call = Action(
                    label: "\(L10n.crisisCall) \(phone)",
                    accessibilityLabel: L10n.crisisCallLineAria(line.name),
                    url: url
                )
            }
            var text: Action?
            if let sms = CrisisCardModel.present(line.sms), let url = CrisisContact.smsURL(sms) {
                text = Action(
                    label: "\(L10n.crisisText) \(sms)",
                    accessibilityLabel: L10n.crisisTextLineAria(line.name),
                    url: url
                )
            }
            var web: Action?
            if let address = CrisisCardModel.present(line.url), let url = CrisisContact.webURL(address) {
                let shown = CrisisContact.displayURL(address)
                web = Action(label: shown, accessibilityLabel: shown, url: url)
            }
            return LineRow(name: line.name, hours: CrisisCardModel.present(line.hours), call: call, text: text, web: web)
        }

        if let url = CrisisContact.webURL(resources.internationalUrl) {
            international = Action(label: L10n.crisisInternational, accessibilityLabel: L10n.crisisInternational, url: url)
        } else {
            international = nil
        }

        countries = resources.availableCountries
            .map { Country(code: $0, name: CrisisCardModel.countryName($0, languageCode: languageCode)) }
            .sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }

        // A pick that differs from the card's country has not been applied yet: keep showing it
        // and say it takes effect from the next message (Android `pendingCountry`).
        var pending: String?
        if let chosen = chosenCountry, chosen != resources.country {
            pending = chosen
        }
        let shown = pending ?? resources.country
        if resources.availableCountries.isEmpty {
            countryButtonTitle = nil
        } else if let shown = shown {
            countryButtonTitle = L10n.crisisNotInCountry(CrisisCardModel.countryName(shown, languageCode: languageCode))
        } else {
            countryButtonTitle = L10n.crisisChooseCountry
        }
        if let pending = pending {
            pendingNote = L10n.crisisRegionSaved(CrisisCardModel.countryName(pending, languageCode: languageCode))
        } else {
            pendingNote = nil
        }
    }

    /// Localized country name for an ISO 3166-1 alpha-2 code; the code itself when unknown.
    static func countryName(_ code: String, languageCode: String) -> String {
        let locale = Locale(identifier: languageCode)
        // Foundation answers an unknown code with its localized "Unknown Region" text, not nil.
        // ZZ is the standard unknown region, so that text is what to treat as "not found".
        let unknown = locale.localizedString(forRegionCode: "ZZ")
        if let name = locale.localizedString(forRegionCode: code),
           !name.trimmingCharacters(in: .whitespaces).isEmpty,
           name != unknown {
            return name
        }
        return code
    }

    /// nil for a missing or blank payload field.
    private static func present(_ value: String?) -> String? {
        guard let value = value, !value.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return nil }
        return value
    }

    /// The region sent with a chat request: the user's pick, else the device's country (BITB-255).
    static func requestRegion(override: String?, deviceRegion: String?) -> (region: String?, isOverride: Bool) {
        if let override = override, !override.isEmpty {
            return (override, true)
        }
        if let device = deviceRegion, device.count == 2 {
            return (device, false)
        }
        return (nil, false)
    }
}
