import Foundation

/// What the Listen / Copy / Share rail needs from a message (BITB-455, Android BITB-205): when it
/// shows and which text it copies, shares and reads. All text is the plain answer: no `**` markers
/// and no `<!-- VERSES: ... -->` trailer.
enum MessageActions {
    /// Finished, normal assistant answers with text. Never streaming, user, error or notice messages.
    static func showsRail(for message: ChatMessage) -> Bool {
        guard message.role == .assistant, message.kind == .normal, !message.isStreaming else {
            return false
        }
        return !plainText(of: message).trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    static func plainText(of message: ChatMessage) -> String {
        return MessageText.plainText(message.content, isStreaming: message.isStreaming)
    }

    /// The question an answer replies to: the message right before it, when that is the user's.
    static func question(before index: Int, in messages: [ChatMessage]) -> String {
        guard index > 0, index < messages.count, messages[index - 1].role == .user else {
            return ""
        }
        return messages[index - 1].content
    }

    /// Android: prefix, blank line, `Q: <question>` (only with a question), blank line, answer.
    static func shareText(prefix: String, question: String, answer: String) -> String {
        let trimmed = question.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty {
            return "\(prefix)\n\n\(answer)"
        }
        return "\(prefix)\n\nQ: \(trimmed)\n\n\(answer)"
    }
}
