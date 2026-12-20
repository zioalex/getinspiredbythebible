import Foundation
import Observation

/// The church-finder sheet (BITB-439). Mirrors Android `ChurchFinderBottomSheet` and
/// `ChatViewModel.searchChurches`: a typed city or place (no device location, no permission), a
/// search that is blocked while the field is blank, and loading / empty / error / results states.
/// The typed text is never written to the diagnostic log.
@MainActor
@Observable
final class ChurchFinderViewModel {
    enum State: Equatable {
        case idle
        case loading
        case loaded([Church])
        case failed(String)
    }

    /// Bound to the text field.
    var location = ""
    private(set) var state: State = .idle
    /// True once Search was pressed with a blank field, so the "required" message shows.
    private(set) var locationTouched = false

    @ObservationIgnored private let api: any SupportAPI
    @ObservationIgnored private let diagnostics: DiagnosticLog

    init(api: any SupportAPI, diagnostics: DiagnosticLog = DiagnosticLog.shared) {
        self.api = api
        self.diagnostics = diagnostics
    }

    var isBlank: Bool {
        return SupportText.trimmed(location).isEmpty
    }

    var isLoading: Bool {
        return state == .loading
    }

    /// The Search button is enabled for a non-blank field and no search in flight (Android).
    var canSearch: Bool {
        return !isBlank && !isLoading
    }

    /// The red "Please enter a city or location" line.
    var showsLocationError: Bool {
        return locationTouched && isBlank
    }

    /// Runs one search; ignored while another is in flight, and blocked (with the error line) for
    /// a blank field.
    func search() async {
        if isLoading { return }
        locationTouched = true
        if isBlank { return }
        let request = ChurchSearchRequest(location: location)
        state = .loading
        do {
            let response = try await api.searchChurches(request)
            state = .loaded(response.churches)
            diagnostics.record(.info, .church, "search ok, \(response.churches.count) results")
        } catch {
            if error is CancellationError { return }
            state = .failed(SupportErrorText.message(for: error))
            diagnostics.record(.warning, .church, "search failed: \(DiagnosticLog.describe(error))")
        }
    }

    /// Back to the empty state when the sheet closes (Android `clearChurchFinderSheet`).
    func reset() {
        state = .idle
        locationTouched = false
    }
}
