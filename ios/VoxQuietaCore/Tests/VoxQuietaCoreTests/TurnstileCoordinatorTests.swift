import XCTest
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
@testable import VoxQuietaCore

/// Scripted token provider: hands out `tokens` in order (nil = timeout), records every call.
actor FakeTokenProvider: TurnstileTokenProvider {
    private var tokens: [String?]
    private let errored: Bool
    private(set) var timeouts: [TimeInterval] = []
    private(set) var resetCount = 0

    init(tokens: [String?], errored: Bool = false) {
        self.tokens = tokens
        self.errored = errored
    }

    func requestToken(timeoutSeconds: TimeInterval) async -> String? {
        timeouts.append(timeoutSeconds)
        if tokens.isEmpty { return nil }
        return tokens.removeFirst()
    }

    func reset() async {
        resetCount += 1
    }

    func hasError() async -> Bool {
        return errored
    }
}

/// Scripted transport: returns `statuses` in order (200 once exhausted), records every request.
actor FakeTransport {
    private var statuses: [Int]
    private(set) var requests: [URLRequest] = []

    init(statuses: [Int]) {
        self.statuses = statuses
    }

    func send(_ request: URLRequest) -> Int {
        requests.append(request)
        if statuses.isEmpty { return 200 }
        return statuses.removeFirst()
    }
}

final class TurnstileCoordinatorTests: XCTestCase {
    private func makeRequest(_ method: String, _ path: String = "/api/v1/chat/stream") -> URLRequest {
        var request = URLRequest(url: URL(string: path)!)
        request.httpMethod = method
        return request
    }

    private func run(
        _ request: URLRequest,
        provider: FakeTokenProvider,
        transport: FakeTransport
    ) async throws -> Int {
        let coordinator = TurnstileCoordinator(provider: provider)
        return try await coordinator.perform(
            request,
            send: { await transport.send($0) },
            statusCode: { $0 }
        )
    }

    private func token(of request: URLRequest) -> String? {
        return request.value(forHTTPHeaderField: TurnstileCoordinator.headerName)
    }

    func testPostAttachesTokenWithFirstAttemptWaitAndConsumesIt() async throws {
        let provider = FakeTokenProvider(tokens: ["t1"])
        let transport = FakeTransport(statuses: [200])
        let status = try await run(makeRequest("POST"), provider: provider, transport: transport)

        let requests = await transport.requests
        let timeouts = await provider.timeouts
        let resets = await provider.resetCount
        XCTAssertEqual(status, 200)
        guard requests.count == 1 else { return XCTFail("expected 1 requests, got \(requests.count)") }
        XCTAssertEqual(token(of: requests[0]), "t1")
        XCTAssertEqual(timeouts, [5])
        XCTAssertEqual(resets, 1, "the single-use token must be consumed")
    }

    func testGetIsUntouched() async throws {
        let provider = FakeTokenProvider(tokens: ["t1"])
        let transport = FakeTransport(statuses: [200])
        _ = try await run(makeRequest("GET", "/api/v1/config"), provider: provider, transport: transport)

        let requests = await transport.requests
        let timeouts = await provider.timeouts
        let resets = await provider.resetCount
        guard requests.count == 1 else { return XCTFail("expected 1 requests, got \(requests.count)") }
        XCTAssertNil(token(of: requests[0]))
        XCTAssertEqual(timeouts, [], "a GET must not wait for or consume a token")
        XCTAssertEqual(resets, 0)
    }

    func testGetWithForbiddenResponseIsNotRetried() async throws {
        let provider = FakeTokenProvider(tokens: ["t1"])
        let transport = FakeTransport(statuses: [403])
        let status = try await run(makeRequest("GET", "/api/v1/config"), provider: provider, transport: transport)

        let requests = await transport.requests
        XCTAssertEqual(status, 403)
        guard requests.count == 1 else { return XCTFail("expected 1 requests, got \(requests.count)") }
    }

    func testTokenConsumedEvenWhenServerFails() async throws {
        let provider = FakeTokenProvider(tokens: ["t1"])
        let transport = FakeTransport(statuses: [500])
        let status = try await run(makeRequest("POST"), provider: provider, transport: transport)

        let requests = await transport.requests
        let resets = await provider.resetCount
        XCTAssertEqual(status, 500)
        guard requests.count == 1 else { return XCTFail("expected 1 requests, got \(requests.count)") }
        XCTAssertEqual(resets, 1)
    }

    func testForbiddenTriggersResetLongerWaitAndExactlyOneRetry() async throws {
        let provider = FakeTokenProvider(tokens: ["t1", "t2"])
        let transport = FakeTransport(statuses: [403, 200])
        let status = try await run(makeRequest("POST"), provider: provider, transport: transport)

        let requests = await transport.requests
        let timeouts = await provider.timeouts
        let resets = await provider.resetCount
        XCTAssertEqual(status, 200)
        guard requests.count == 2 else { return XCTFail("expected 2 requests, got \(requests.count)") }
        XCTAssertEqual(token(of: requests[0]), "t1")
        XCTAssertEqual(token(of: requests[1]), "t2")
        XCTAssertEqual(timeouts, [5, 8])
        XCTAssertEqual(resets, 3, "consume after attempt 1, reset on 403, consume after the retry")
    }

    func testSecondForbiddenSurfacesWithoutThirdAttempt() async throws {
        let provider = FakeTokenProvider(tokens: ["t1", "t2", "t3"])
        let transport = FakeTransport(statuses: [403, 403, 200])
        let status = try await run(makeRequest("POST"), provider: provider, transport: transport)

        let requests = await transport.requests
        XCTAssertEqual(status, 403)
        guard requests.count == 2 else { return XCTFail("expected 2 requests, got \(requests.count)") }
    }

    func testTimeoutFailsOpenAndSendsWithoutToken() async throws {
        let provider = FakeTokenProvider(tokens: [nil])
        let transport = FakeTransport(statuses: [200])
        let status = try await run(makeRequest("POST"), provider: provider, transport: transport)

        let requests = await transport.requests
        let resets = await provider.resetCount
        XCTAssertEqual(status, 200)
        guard requests.count == 1 else { return XCTFail("expected 1 requests, got \(requests.count)") }
        XCTAssertNil(token(of: requests[0]))
        XCTAssertEqual(resets, 0, "no token was attached, so nothing is consumed")
    }

    func testTimeoutThenServerForbiddenRetriesOnceWithoutTokenAndSurfaces403() async throws {
        let provider = FakeTokenProvider(tokens: [nil, nil])
        let transport = FakeTransport(statuses: [403, 403])
        let status = try await run(makeRequest("POST"), provider: provider, transport: transport)

        let requests = await transport.requests
        let timeouts = await provider.timeouts
        XCTAssertEqual(status, 403)
        guard requests.count == 2 else { return XCTFail("expected 2 requests, got \(requests.count)") }
        XCTAssertNil(token(of: requests[0]))
        XCTAssertNil(token(of: requests[1]))
        XCTAssertEqual(timeouts, [5, 8])
    }

    func testWidgetErrorSkipsFirstWaitButRetryStillWaits() async throws {
        let provider = FakeTokenProvider(tokens: ["fresh"], errored: true)
        let transport = FakeTransport(statuses: [403, 200])
        let status = try await run(makeRequest("POST"), provider: provider, transport: transport)

        let requests = await transport.requests
        let timeouts = await provider.timeouts
        XCTAssertEqual(status, 200)
        guard requests.count == 2 else { return XCTFail("expected 2 requests, got \(requests.count)") }
        XCTAssertNil(token(of: requests[0]))
        XCTAssertEqual(token(of: requests[1]), "fresh")
        XCTAssertEqual(timeouts, [8], "the first attempt fails open at once; the retry waits")
    }

    func testUngatedPathsPassThroughUntouched() async throws {
        for path in ["/api/v1/client-events", "/api/v1/chat/finalize", "/api/v1/chat/finalize/"] {
            let provider = FakeTokenProvider(tokens: ["t1"])
            let transport = FakeTransport(statuses: [403])
            let status = try await run(makeRequest("POST", path), provider: provider, transport: transport)

            let requests = await transport.requests
            let timeouts = await provider.timeouts
            let resets = await provider.resetCount
            XCTAssertEqual(status, 403, path)
            guard requests.count == 1 else { return XCTFail("expected 1 requests, got \(requests.count)") }
            XCTAssertNil(token(of: requests[0]), path)
            XCTAssertEqual(timeouts, [], path)
            XCTAssertEqual(resets, 0, path)
        }
    }

    func testConfigurableWaits() async throws {
        let provider = FakeTokenProvider(tokens: ["a", "b"])
        let transport = FakeTransport(statuses: [403, 200])
        let coordinator = TurnstileCoordinator(provider: provider, waitSeconds: 1, retryWaitSeconds: 2)
        _ = try await coordinator.perform(
            makeRequest("POST"),
            send: { await transport.send($0) },
            statusCode: { $0 }
        )
        let timeouts = await provider.timeouts
        XCTAssertEqual(timeouts, [1, 2])
    }

    func testPostMethodIsCaseInsensitive() async throws {
        let provider = FakeTokenProvider(tokens: ["t1"])
        let transport = FakeTransport(statuses: [200])
        _ = try await run(makeRequest("post"), provider: provider, transport: transport)

        let requests = await transport.requests
        XCTAssertEqual(token(of: requests[0]), "t1")
    }

    func testTokenIsResetWhenSendThrowsAfterAttachingIt() async throws {
        let provider = FakeTokenProvider(tokens: ["t1"])
        let coordinator = TurnstileCoordinator(provider: provider)
        do {
            _ = try await coordinator.perform(
                makeRequest("POST"),
                send: { (_: URLRequest) async throws -> Int in throw FakeFailure.boom },
                statusCode: { $0 }
            )
            XCTFail("expected the failure to propagate")
        } catch {
            XCTAssertTrue(error is FakeFailure)
        }
        let resets = await provider.resetCount
        XCTAssertEqual(resets, 1, "a token that may have reached the server must not be reused")
    }

    func testTokenIsResetWhenRetryThrows() async throws {
        let provider = FakeTokenProvider(tokens: ["t1", "t2"])
        let transport = FakeTransport(statuses: [403])
        let coordinator = TurnstileCoordinator(provider: provider)
        do {
            _ = try await coordinator.perform(
                makeRequest("POST"),
                send: { (request: URLRequest) async throws -> Int in
                    let status = await transport.send(request)
                    let attempts = await transport.requests.count
                    if attempts >= 2 { throw FakeFailure.boom }
                    return status
                },
                statusCode: { $0 }
            )
            XCTFail("expected the failure to propagate")
        } catch {
            XCTAssertTrue(error is FakeFailure)
        }
        let resets = await provider.resetCount
        XCTAssertEqual(resets, 3, "consume, reset on 403, consume the retry token even though it threw")
    }
}

enum FakeFailure: Error {
    case boom
}
