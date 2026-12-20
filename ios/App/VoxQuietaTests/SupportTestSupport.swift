import XCTest
@testable import VoxQuieta

/// Scripted church-search and contact API for the BITB-439 view-model tests.
@MainActor
final class FakeSupportAPI: SupportAPI {
    var churchResult: Result<ChurchSearchResponse, Error> = .success(ChurchSearchResponse(churches: []))
    var contactResult: Result<Void, Error> = .success(())
    private(set) var churchRequests: [ChurchSearchRequest] = []
    private(set) var contactRequests: [ContactRequest] = []
    /// Suspends a call after it was recorded, so a test can act while it is in flight.
    var churchWait: (() async -> Void)?
    var contactWait: (() async -> Void)?

    func searchChurches(_ request: ChurchSearchRequest) async throws -> ChurchSearchResponse {
        churchRequests.append(request)
        if let wait = churchWait {
            await wait()
        }
        return try churchResult.get()
    }

    func submitContact(_ request: ContactRequest) async throws {
        contactRequests.append(request)
        if let wait = contactWait {
            await wait()
        }
        try contactResult.get()
    }
}

enum SupportTestSupport {
    /// A diagnostic log with a fixed clock, so lines are comparable.
    static func makeLog(capacity: Int = 50) -> DiagnosticLog {
        return DiagnosticLog(capacity: capacity, clock: { Date(timeIntervalSince1970: 1_800_000_000) })
    }
}
