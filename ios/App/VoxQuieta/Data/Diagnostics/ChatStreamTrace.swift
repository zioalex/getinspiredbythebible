import Foundation
import VoxQuietaCore

/// What a chat reply looked like on the wire, for the diagnostic log (BITB-557): sizes, counts and
/// times only, never any of the text. A crisis card is deliberately not noted: the report is sent
/// with an email address, and that would record something sensitive about the person.
struct ChatStreamTrace {
    let started: Date
    private(set) var characters = 0
    private(set) var hasCompletion = false
    private(set) var followUps = 0
    private(set) var hasErrorEvent = false

    /// Takes one event and returns the line to log for it, if any.
    mutating func note(_ event: StreamEvent, at now: Date) -> String? {
        switch event {
        case .metadata:
            return nil
        case .content(let chunk):
            let isFirstText = characters == 0 && !chunk.text.isEmpty
            characters += chunk.text.count
            // A `done` chunk ends the reply like a completion does.
            if chunk.done { hasCompletion = true }
            return isFirstText ? "stream first text after \(milliseconds(to: now)) ms" : nil
        case .completion(let completion):
            hasCompletion = true
            followUps = completion.followUps.count
            // The corrected text replaces the streamed one, so its length is what is on screen.
            if let corrected = completion.correctedMessage, !corrected.isEmpty {
                characters = corrected.count
            }
            return nil
        case .crisisResources:
            return nil
        case .error(let error):
            hasErrorEvent = true
            return "stream error event \(error.code)"
        }
    }

    func summary(_ outcome: String, at now: Date) -> String {
        var line = "stream \(outcome): \(characters) chars, \(milliseconds(to: now)) ms"
        line += ", completion \(hasCompletion ? "yes" : "no"), followups \(followUps)"
        if hasErrorEvent { line += ", error event" }
        return line
    }

    private func milliseconds(to now: Date) -> Int {
        return max(0, Int(now.timeIntervalSince(started) * 1000))
    }
}
