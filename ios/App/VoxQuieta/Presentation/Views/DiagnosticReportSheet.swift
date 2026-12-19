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

/// The diagnostic report (BITB-439), from Settings. Shows exactly what a report contains (device
/// and app facts, the recent log) and lets the person Share it through the iOS share sheet or
/// Copy it. Nothing is uploaded; it leaves the phone only when they choose to share it.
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
            List {
                Section {
                    Text(L10n.diagnosticSubtitle)
                        .font(.subheadline)
                    Text(L10n.diagnosticNote)
                        .font(.footnote)
                        .foregroundStyle(Theme.onSurfaceVariant)
                }
                .listRowBackground(Theme.surface)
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
                } header: {
                    Text(L10n.diagnosticLogSection)
                }
                .listRowBackground(Theme.surface)
                Section {
                    Button {
                        showShare = true
                    } label: {
                        Label(L10n.diagnosticShare, systemImage: "square.and.arrow.up")
                            .frame(maxWidth: .infinity, minHeight: 44)
                    }
                    .buttonStyle(.borderedProminent)
                    Button {
                        model.copy()
                    } label: {
                        Label(L10n.diagnosticCopy, systemImage: "doc.on.doc")
                            .frame(maxWidth: .infinity, minHeight: 44)
                    }
                    .buttonStyle(.bordered)
                    if model.didCopy {
                        Text(L10n.diagnosticCopied)
                            .font(.footnote)
                            .foregroundStyle(Theme.onSurfaceVariant)
                    }
                }
                .listRowBackground(Color.clear)
            }
            .vqList()
            .navigationTitle(L10n.diagnosticTitle)
            .navigationBarTitleDisplayMode(.inline)
            .vqNavigationBar()
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button(L10n.done) { dismiss() }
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
    }
}
