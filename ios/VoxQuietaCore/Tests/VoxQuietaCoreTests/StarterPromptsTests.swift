import XCTest
@testable import VoxQuietaCore

/// A small deterministic generator (SplitMix64) so the chooser can be tested with a seed.
struct SeededGenerator: RandomNumberGenerator {
    private var state: UInt64

    init(seed: UInt64) {
        state = seed
    }

    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var value = state
        value = (value ^ (value >> 30)) &* 0xBF58_476D_1CE4_E5B9
        value = (value ^ (value >> 27)) &* 0x94D0_49BB_1331_11EB
        return value ^ (value >> 31)
    }
}

final class StarterPromptsTests: XCTestCase {
    private let hundred = (1...100).map { "Prompt \($0)" }

    func testChoosesFourDistinctPromptsOutOfOneHundred() {
        for seed in UInt64(1)...UInt64(50) {
            var generator = SeededGenerator(seed: seed)
            let chosen = StarterPrompts.choose(from: hundred, using: &generator)
            XCTAssertEqual(chosen.count, 4)
            XCTAssertEqual(Set(chosen).count, 4, "seed \(seed) repeated a prompt")
            XCTAssertTrue(Set(chosen).isSubset(of: Set(hundred)))
        }
    }

    func testSameSeedGivesTheSamePromptsAndDifferentSeedsDiffer() {
        var first = SeededGenerator(seed: 42)
        var second = SeededGenerator(seed: 42)
        XCTAssertEqual(
            StarterPrompts.choose(from: hundred, using: &first),
            StarterPrompts.choose(from: hundred, using: &second)
        )
        var seen = Set<[String]>()
        for seed in UInt64(1)...UInt64(20) {
            var generator = SeededGenerator(seed: seed)
            seen.insert(StarterPrompts.choose(from: hundred, using: &generator))
        }
        XCTAssertGreaterThan(seen.count, 10)
    }

    func testFewerPromptsThanChipsReturnsAllOfThem() {
        var generator = SeededGenerator(seed: 7)
        let chosen = StarterPrompts.choose(from: ["A", "B"], using: &generator)
        XCTAssertEqual(Set(chosen), ["A", "B"])
        XCTAssertEqual(chosen.count, 2)
    }

    func testEmptyInputAndZeroCountReturnNothing() {
        var generator = SeededGenerator(seed: 7)
        XCTAssertTrue(StarterPrompts.choose(from: [], using: &generator).isEmpty)
        XCTAssertTrue(StarterPrompts.choose(from: hundred, count: 0, using: &generator).isEmpty)
    }

    func testDuplicateTextsNeverComeBackTwice() {
        // A catalog with repeats (Korean has two identical prompts): equal strings count once.
        let withDuplicates = ["A", "B", "A", "C", "B", "A", "D"]
        for seed in UInt64(1)...UInt64(50) {
            var generator = SeededGenerator(seed: seed)
            let chosen = StarterPrompts.choose(from: withDuplicates, using: &generator)
            XCTAssertEqual(chosen.count, 4)
            XCTAssertEqual(Set(chosen).count, 4, "seed \(seed)")
        }
        var generator = SeededGenerator(seed: 3)
        XCTAssertEqual(Set(StarterPrompts.choose(from: ["X", "X", "X"], using: &generator)), ["X"])
        var again = SeededGenerator(seed: 3)
        XCTAssertEqual(StarterPrompts.choose(from: ["X", "X", "X"], using: &again).count, 1)
    }

    func testSystemGeneratorOverloadReturnsFourDistinctPrompts() {
        let chosen = StarterPrompts.choose(from: hundred)
        XCTAssertEqual(Set(chosen).count, StarterPrompts.chipCount)
    }
}
