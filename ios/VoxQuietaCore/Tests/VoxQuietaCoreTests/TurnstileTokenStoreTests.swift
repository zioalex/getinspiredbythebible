import XCTest
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
@testable import VoxQuietaCore

final class TurnstileTokenStoreTests: XCTestCase {
    /// Sleep that never finishes in real time unless cancelled (the store cancels it on delivery).
    private let longSleep: @Sendable (TimeInterval) async -> Void = { _ in
        try? await Task.sleep(nanoseconds: 120_000_000_000)
    }

    /// Sleep that returns at once: every wait times out immediately.
    private let instantSleep: @Sendable (TimeInterval) async -> Void = { _ in }

    private func waitForWaiter(_ store: TurnstileTokenStore) async {
        var spins = 0
        while spins < 100_000 {
            let count = await store.pendingWaiterCount
            if count > 0 { return }
            spins += 1
            await Task.yield()
        }
    }

    func testCachedTokenIsReturnedImmediately() async {
        let store = TurnstileTokenStore(sleep: instantSleep)
        await store.receive(token: "cached")
        let token = await store.requestToken(timeoutSeconds: 5)
        XCTAssertEqual(token, "cached")
    }

    func testTimeoutReturnsNilWithoutRealWaiting() async {
        let store = TurnstileTokenStore(sleep: instantSleep)
        let token = await store.requestToken(timeoutSeconds: 5)
        XCTAssertNil(token)
        let waiting = await store.pendingWaiterCount
        XCTAssertEqual(waiting, 0)
    }

    func testTokenArrivingWhileWaitingIsDelivered() async {
        let store = TurnstileTokenStore(sleep: longSleep)
        let pending = Task { await store.requestToken(timeoutSeconds: 5) }
        await waitForWaiter(store)
        await store.receive(token: "late")
        let token = await pending.value
        XCTAssertEqual(token, "late")
    }

    func testResetClearsTokenAndCallsHandler() async {
        let flag = ResetFlag()
        let store = TurnstileTokenStore(sleep: instantSleep, onReset: { await flag.mark() })
        await store.receive(token: "t1")
        await store.reset()
        let marked = await flag.count
        XCTAssertEqual(marked, 1)
        let token = await store.requestToken(timeoutSeconds: 5)
        XCTAssertNil(token, "a reset token must not be handed out again")
    }

    func testFailSetsErrorAndReceiveClearsIt() async {
        let store = TurnstileTokenStore(sleep: instantSleep)
        await store.fail()
        let errored = await store.hasError()
        XCTAssertTrue(errored)
        await store.receive(token: "ok")
        let stillErrored = await store.hasError()
        XCTAssertFalse(stillErrored)
    }

    func testExpireDropsToken() async {
        let store = TurnstileTokenStore(sleep: instantSleep)
        await store.receive(token: "t1")
        await store.expire()
        let token = await store.requestToken(timeoutSeconds: 5)
        XCTAssertNil(token)
    }

    func testStoreWorksUnderCoordinator() async throws {
        let store = TurnstileTokenStore(sleep: instantSleep)
        await store.receive(token: "t1")
        let transport = FakeTransport(statuses: [200])
        var request = URLRequest(url: URL(string: "/api/v1/chat/stream")!)
        request.httpMethod = "POST"
        let coordinator = TurnstileCoordinator(provider: store)
        let status = try await coordinator.perform(
            request,
            send: { await transport.send($0) },
            statusCode: { $0 }
        )
        let requests = await transport.requests
        XCTAssertEqual(status, 200)
        XCTAssertEqual(requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName), "t1")
        let after = await store.requestToken(timeoutSeconds: 5)
        XCTAssertNil(after, "the token was consumed by the request")
    }
}

actor ResetFlag {
    private(set) var count = 0

    func mark() {
        count += 1
    }
}
