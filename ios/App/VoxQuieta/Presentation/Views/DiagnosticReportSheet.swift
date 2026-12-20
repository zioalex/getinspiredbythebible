import SwiftUI
import UIKit

/// The iOS share sheet (`UIActivityViewController`) for a piece of text.
struct ActivityView: UIViewControllerRepresentable {
    let items: [Any]

    func makeUIViewController(context: Context) -> UIActivityViewController {
        return UIActivityViewController(activityItems: items, applicationActivities: nil)
    }

    func updateUIViewController(_ uiViewController: UIActivityViewController, context: Context) {}
}

/// The bug report (BITB-439), from Settings. Mirrors Android `DiagnosticReportBottomSheet`: what
/// were you doing, what did you expect, a required email, **Send report with log** (through the
/// contact endpoint) and "save the log to this device" (the iOS share sheet). Below, the sheet shows
/// exactly what a report contains (device and app facts, the recent log) with Copy.
@MainActor
struct DiagnosticReportSheet: View {
    @State private var model: DiagnosticReportViewModel
    @State private var showShare = false
    @Environment(\.dismiss) private var dismiss

    init(model: DiagnosticReportViewModel) {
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
            .navigationTitle(L10n.diagnosticTitle)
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
        .sheet(isPresented: $showShare) {
            ActivityView(items: [model.reportText])
                .presentationDetents([.medium, .large])
        }
        .onAppear { model.refresh() }
        .onChange(of: model.doing) { _, _ in model.enforceLimits() }
        .onChange(of: model.expected) { _, _ in model.enforceLimits() }
        .onChange(of: model.email) { _, _ in model.enforceLimits() }
        .onDisappear { model.reset() }
    }

    private var form: some View {
        Form {
            Section {
                Text(L10n.diagnosticSubtitle)
                    .font(.subheadline)
            }
            .listRowBackground(Theme.surface)
            Section {
                TextField(L10n.diagnosticDoingLabel, text: $model.doing, prompt: Text(L10n.diagnosticDoingPlaceholder), axis: .vertical)
                    .lineLimit(3...6)
                    .disabled(model.isSubmitting)
                if model.touched && model.doingMissing {
                    errorText(L10n.contactMessageRequired)
                }
            } header: {
                Text(L10n.diagnosticDoingLabel)
            }
            .listRowBackground(Theme.surface)
            Section {
                TextField(L10n.diagnosticExpectedLabel, text: $model.expected, prompt: Text(L10n.diagnosticExpectedPlaceholder), axis: .vertical)
                    .lineLimit(3...6)
                    .disabled(model.isSubmitting)
                if model.touched && model.expectedMissing {
                    errorText(L10n.contactMessageRequired)
                }
            } header: {
                Text(L10n.diagnosticExpectedLabel)
            }
            .listRowBackground(Theme.surface)
            Section {
                TextField(L10n.contactEmailLabel, text: $model.email, prompt: Text(L10n.contactEmailPlaceholder))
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
                Text(L10n.diagnosticNote)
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
                            Text(L10n.diagnosticSend)
                        }
                    }
                    .frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(.borderedProminent)
                .disabled(!model.canSubmit)
                .accessibilityLabel(L10n.diagnosticSend)
                Button {
                    showShare = true
                } label: {
                    Label(L10n.diagnosticShare, systemImage: "square.and.arrow.up")
                        .frame(maxWidth: .infinity, minHeight: 44)
                }
                .disabled(model.isSubmitting)
            }
            .listRowBackground(Color.clear)
            Section {
                Text(verbatim: model.info.summary)
                    .font(.footnote.monospaced())
                    .textSelection(.enabled)
            } header: {
                Text(L10n.diagnosticDeviceSection)
            }
            .listRowBackground(Theme.surface)
            Section {
                if model.lines.isEmpty {
                    Text(L10n.diagnosticLogEmpty)
                        .font(.footnote)
                        .foregroundStyle(Theme.onSurfaceVariant)
                } else {
                    ForEach(Array(model.lines.enumerated()), id: \.offset) { _, line in
                        Text(verbatim: line)
                            .font(.caption.monospaced())
                            .textSelection(.enabled)
                    }
                }
                Button {
                    model.copy()
                } label: {
                    Label(L10n.diagnosticCopy, systemImage: "doc.on.doc")
                        .frame(minHeight: 44)
                }
                if model.didCopy {
                    Text(L10n.diagnosticCopied)
                        .font(.footnote)
                        .foregroundStyle(Theme.onSurfaceVariant)
                }
            } header: {
                Text(L10n.diagnosticLogSection)
            }
            .listRowBackground(Theme.surface)
        }
        .vqList()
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
            Text(L10n.diagnosticSuccessTitle)
                .font(.title3.weight(.semibold))
                .multilineTextAlignment(.center)
                .accessibilityAddTraits(.isHeader)
            Text(L10n.diagnosticSuccessDescription)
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
