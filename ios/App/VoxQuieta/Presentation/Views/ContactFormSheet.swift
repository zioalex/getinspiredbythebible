import SwiftUI

/// The contact form (BITB-439), from Settings. Mirrors Android `ContactFormBottomSheet`: a subject
/// menu, the message (or the two bug-report answers), a required email, the 90-day privacy note,
/// Send with a spinner, and a success screen. Nothing typed is logged.
@MainActor
struct ContactFormSheet: View {
    @State private var model: ContactViewModel
    @Environment(\.dismiss) private var dismiss

    init(model: ContactViewModel) {
        _model = State(initialValue: model)
    }

    var body: some View {
        NavigationStack {
            Group {
                if model.state == .success {
                    successView
                } else {
                    form
                }
            }
            .background(Theme.background.ignoresSafeArea())
            .navigationTitle(L10n.contactOpen)
            .navigationBarTitleDisplayMode(.inline)
            .vqNavigationBar()
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(L10n.crisisCancel) { dismiss() }
                }
            }
        }
        .vqScreen()
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        .onDisappear { model.reset() }
    }

    private var form: some View {
        Form {
            Section {
                Picker(L10n.contactSubjectLabel, selection: $model.draft.subject) {
                    ForEach(ContactSubject.allCases) { subject in
                        Text(subject.title).tag(subject)
                    }
                }
                .disabled(model.isSubmitting)
            } footer: {
                Text(L10n.contactSubtitle)
            }
            .listRowBackground(Theme.surface)

            if model.draft.isBug {
                Section {
                    field(L10n.contactBugStepsPlaceholder, text: $model.draft.steps)
                    if model.showsStepsError {
                        errorText(L10n.contactMessageRequired)
                    }
                } header: {
                    Text(L10n.contactBugStepsLabel)
                }
                .listRowBackground(Theme.surface)
                Section {
                    field(L10n.contactBugExpectedPlaceholder, text: $model.draft.expected)
                    if model.showsExpectedError {
                        errorText(L10n.contactMessageRequired)
                    }
                } header: {
                    Text(L10n.contactBugExpectedLabel)
                }
                .listRowBackground(Theme.surface)
            } else {
                Section {
                    field(L10n.contactMessagePlaceholder, text: $model.draft.message)
                    if model.showsMessageError {
                        errorText(L10n.contactMessageRequired)
                    }
                } header: {
                    Text(L10n.contactMessageLabel)
                }
                .listRowBackground(Theme.surface)
            }

            Section {
                TextField(L10n.contactEmailLabel, text: $model.draft.email, prompt: Text(L10n.contactEmailPlaceholder))
                    .keyboardType(.emailAddress)
                    .textContentType(.emailAddress)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .disabled(model.isSubmitting)
                if let text = model.emailErrorText {
                    errorText(text)
                }
            } header: {
                Text(L10n.contactEmailLabel)
            } footer: {
                Text(L10n.contactPrivacyNote)
            }
            .listRowBackground(Theme.surface)

            Section {
                if case .failed(let message) = model.state {
                    errorText(message)
                }
                Button {
                    Task { await model.submit() }
                } label: {
                    Group {
                        if model.isSubmitting {
                            ProgressView()
                        } else {
                            Text(L10n.contactSend)
                        }
                    }
                    .frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(.borderedProminent)
                .disabled(!model.canSubmit)
                .accessibilityLabel(L10n.contactSend)
            }
            .listRowBackground(Color.clear)
        }
        .vqList()
    }

    private func field(_ placeholder: String, text: Binding<String>) -> some View {
        return TextField(placeholder, text: text, axis: .vertical)
            .lineLimit(4...8)
            .disabled(model.isSubmitting)
    }

    private func errorText(_ text: String) -> some View {
        return Text(text)
            .font(.footnote)
            .foregroundStyle(Theme.error)
    }

    private var successView: some View {
        VStack(spacing: 12) {
            Image(systemName: "checkmark.circle.fill")
                .font(.system(size: 48))
                .foregroundStyle(Theme.primary)
                .accessibilityHidden(true)
            Text(L10n.contactSuccessTitle)
                .font(.title3.weight(.semibold))
                .multilineTextAlignment(.center)
                .accessibilityAddTraits(.isHeader)
            Text(L10n.contactSuccessDescription)
                .font(.body)
                .foregroundStyle(Theme.onSurfaceVariant)
                .multilineTextAlignment(.center)
            Button(L10n.done) { dismiss() }
                .buttonStyle(.borderedProminent)
                .frame(minHeight: 44)
                .padding(.top, 8)
        }
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
