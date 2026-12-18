import Foundation

/// Picks the starter-question chips shown on the welcome screen (BITB-437).
public enum StarterPrompts {
    /// How many chips the welcome screen shows.
    public static let chipCount = 4

    /// `count` distinct (by text) prompts chosen at random from `prompts`, in random order. With fewer than
    /// `count` prompts, all of them are returned. The generator is injectable so tests are
    /// deterministic; the app passes the system generator.
    public static func choose<G: RandomNumberGenerator>(
        from prompts: [String],
        count: Int = StarterPrompts.chipCount,
        using generator: inout G
    ) -> [String] {
        // Equal texts count once (a language can repeat a prompt), keeping the first of each.
        var seen = Set<String>()
        var pool: [String] = []
        for prompt in prompts where seen.insert(prompt).inserted {
            pool.append(prompt)
        }
        let wanted = min(max(count, 0), pool.count)
        var chosen: [String] = []
        while chosen.count < wanted {
            let pick = Int.random(in: 0..<pool.count, using: &generator)
            chosen.append(pool.remove(at: pick))
        }
        return chosen
    }

    /// The same, with the system random number generator.
    public static func choose(from prompts: [String], count: Int = StarterPrompts.chipCount) -> [String] {
        var generator = SystemRandomNumberGenerator()
        return choose(from: prompts, count: count, using: &generator)
    }
}
