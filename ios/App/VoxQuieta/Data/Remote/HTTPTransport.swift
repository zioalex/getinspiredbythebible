import Foundation

struct HTTPResult {
    let statusCode: Int
    let data: Data
}

/// A streamed response. On a non-2xx status the body has been read into `errorBody` (so the
/// connection is closed, which matters for a 403 that is about to be retried) and `lines` is empty.
struct StreamResponse {
    let statusCode: Int
    let lines: AsyncThrowingStream<String, Error>
    let errorBody: String
}

/// The only seam between the API client and the network, so tests can fake it.
protocol HTTPTransport {
    func send(_ request: URLRequest) async throws -> HTTPResult
    func stream(_ request: URLRequest) async throws -> StreamResponse
}

struct URLSessionTransport: HTTPTransport {
    let session: URLSession

    init(session: URLSession = .shared) {
        self.session = session
    }

    func send(_ request: URLRequest) async throws -> HTTPResult {
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        return HTTPResult(statusCode: http.statusCode, data: data)
    }

    func stream(_ request: URLRequest) async throws -> StreamResponse {
        let (bytes, response) = try await session.bytes(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        if !(200..<300).contains(http.statusCode) {
            var body = ""
            for try await line in bytes.lines {
                body += line + "\n"
                if body.count > 4096 { break }
            }
            let empty = AsyncThrowingStream<String, Error> { continuation in
                continuation.finish()
            }
            return StreamResponse(statusCode: http.statusCode, lines: empty, errorBody: body)
        }
        let lines = AsyncThrowingStream<String, Error> { continuation in
            let task = Task {
                do {
                    for try await line in bytes.lines {
                        continuation.yield(line)
                    }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in
                task.cancel()
            }
        }
        return StreamResponse(statusCode: http.statusCode, lines: lines, errorBody: "")
    }
}
