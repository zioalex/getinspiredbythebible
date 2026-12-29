import UIKit
import XCTest
@testable import VoxQuieta

/// The scroll position lines of the diagnostic report (BITB-558).
@MainActor
final class ScrollTraceTests: XCTestCase {
    private let clock = TestClock()
    private let log = SupportTestSupport.makeLog()

    private func makeTrace(_ list: UIScrollView) -> ScrollTrace {
        let probe = UIView()
        list.addSubview(probe)
        let clock = self.clock
        let trace = ScrollTrace(log: log, now: { clock.date }, settleSeconds: 60)
        trace.probe = probe
        return trace
    }

    private func makeList() -> UIScrollView {
        let list = UIScrollView(frame: CGRect(x: 0, y: 0, width: 375, height: 600))
        list.contentSize = CGSize(width: 375, height: 2000)
        list.contentOffset = CGPoint(x: 0, y: 1500)
        return list
    }

    func testALineHoldsThePositionAndTheRows() {
        let list = makeList()
        let trace = makeTrace(list)
        trace.rowAppeared(7)
        trace.rowAppeared(9)
        trace.rowAppeared(8)
        trace.rowDisappeared(7)

        trace.note("new chat", messages: 10)

        XCTAssertEqual(log.lines.count, 1)
        XCTAssertTrue(
            log.lines[0].hasSuffix(
                "I/chat: scroll new chat: y 1500 of 2000 view 600 top 0 end 100 rows 2 from 8 to 9 msgs 10"
            ),
            log.lines[0]
        )
    }

    func testOneDragIsLoggedOnce() {
        let trace = makeTrace(makeList())

        trace.dragChanged(messages: 2)
        clock.advance(0.5)
        trace.dragChanged(messages: 2)
        clock.advance(0.5)
        trace.dragChanged(messages: 2)
        XCTAssertEqual(log.lines.count, 1)

        clock.advance(2)
        trace.dragChanged(messages: 2)
        XCTAssertEqual(log.lines.count, 2)
    }

    func testAStreamingReplyIsLoggedAtItsFirstTextAndThenEveryTwoSeconds() {
        let trace = makeTrace(makeList())

        trace.textChanged(hasText: false, streaming: true, messages: 2)
        trace.textChanged(hasText: true, streaming: false, messages: 2)
        XCTAssertTrue(log.lines.isEmpty)

        trace.textChanged(hasText: true, streaming: true, messages: 2)
        clock.advance(1)
        trace.textChanged(hasText: true, streaming: true, messages: 2)
        XCTAssertEqual(log.lines.count, 1)
        XCTAssertTrue(log.lines[0].contains("scroll first text:"), log.lines[0])

        clock.advance(1)
        trace.textChanged(hasText: true, streaming: true, messages: 2)
        XCTAssertEqual(log.lines.count, 2)
        XCTAssertTrue(log.lines[1].contains("scroll streaming:"), log.lines[1])
    }
}
