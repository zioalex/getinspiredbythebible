import SwiftUI
import VoxQuietaCore

/// The crisis contacts shown above the answer on a self-harm or threat-to-others turn
/// (BITB-255). Mirrors Android `CrisisResourcesCard.kt`: every contact is a button of at least
/// 44 pt that opens the dialer, the messages composer or the browser through the system, so no
/// permission is needed and nothing is called without the person confirming.
@MainActor
struct CrisisCardView: View {
    let resources: CrisisResources
    let languageCode: String
    let onCountrySelected: (String) -> Void

    @Environment(\.openURL) private var openURL
    @State private var chosenCountry: String?
    @State private var showPicker = false

    var body: some View {
        let model = CrisisCardModel(resources: resources, chosenCountry: chosenCountry, languageCode: languageCode)
        VStack(alignment: .leading, spacing: 10) {
            Text(model.heading)
                .font(.headline)
                .accessibilityAddTraits(.isHeader)
            if let emergency = model.emergency {
                Button {
                    openURL(emergency.url)
                } label: {
                    Label(emergency.label, systemImage: "phone.fill")
                        .frame(maxWidth: .infinity, minHeight: 44)
                        .foregroundStyle(Theme.onError)
                }
                .buttonStyle(.borderedProminent)
                .tint(Theme.error)
                .accessibilityLabel(emergency.accessibilityLabel)
            }
            if let hint = model.fallbackHint {
                Button {
                    openURL(hint.url)
                } label: {
                    Text(hint.label)
                        .underline()
                        .multilineTextAlignment(.leading)
                        .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                }
                .buttonStyle(.plain)
            }
            ForEach(Array(model.lines.enumerated()), id: \.offset) { _, line in
                lineRow(line)
            }
            if let international = model.international {
                Button(international.label) {
                    openURL(international.url)
                }
                .frame(minHeight: 44)
            }
            if let title = model.countryButtonTitle {
                Button(title) {
                    showPicker = true
                }
                .frame(minHeight: 44)
            }
            if let note = model.pendingNote {
                Text(note)
                    .font(.footnote)
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.errorContainer, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .accessibilityElement(children: .contain)
        .onAppear {
            // Android's card is a polite live region: say the heading when the card appears.
            UIAccessibility.post(notification: .announcement, argument: model.heading)
        }
        .sheet(isPresented: $showPicker) {
            countryPicker(model.countries)
        }
    }

    private func lineRow(_ line: CrisisCardModel.LineRow) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(line.name)
                .font(.subheadline.weight(.semibold))
            if let hours = line.hours {
                Text(hours)
                    .font(.footnote)
            }
            if let call = line.call {
                contactButton(call)
            }
            if let text = line.text {
                contactButton(text)
            }
            if let web = line.web {
                Button(web.label) {
                    openURL(web.url)
                }
                .font(.footnote)
                .frame(minHeight: 44)
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
    }

    private func contactButton(_ action: CrisisCardModel.Action) -> some View {
        Button {
            openURL(action.url)
        } label: {
            Text(action.label)
                .frame(maxWidth: .infinity, minHeight: 44)
        }
        .buttonStyle(.bordered)
        .accessibilityLabel(action.accessibilityLabel)
    }

    private func countryPicker(_ countries: [CrisisCardModel.Country]) -> some View {
        NavigationStack {
            List(countries) { country in
                Button(country.name) {
                    chosenCountry = country.code
                    showPicker = false
                    onCountrySelected(country.code)
                }
                .frame(minHeight: 44, alignment: .leading)
                .listRowBackground(Theme.surface)
            }
            .vqList()
            .navigationTitle(L10n.crisisChooseCountry)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(L10n.crisisCancel) {
                        showPicker = false
                    }
                }
            }
        }
    }
}
