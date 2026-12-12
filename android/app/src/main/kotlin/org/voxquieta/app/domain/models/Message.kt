package org.voxquieta.app.domain.models

/**
 * Represents a single chat message in the conversation.
 *
 * @param id Locally-generated UUID for list keys and Room primary key.
 * @param role Either "user" or "assistant".
 * @param content Full text content.
 * @param verses Scripture verses referenced in this message (assistant only).
 * @param isStreaming True while the assistant is still generating this message.
 * @param isError True when the message represents a failed streaming attempt.
 * @param messageId Backend-assigned UUID for the assistant response. In-memory only
 *   (not persisted to Room). Populated when the SSE metadata event is received.
 * @param feedbackRating In-memory only (not persisted to Room). Set after the user
 *   taps 👍 or 👎. Null means no feedback has been given yet.
 * @param followUps Suggested follow-up questions the server returned with this assistant
 *   message (BITB-254). In-memory only (not persisted to Room). Echoed back in
 *   `conversation_history` so the model keeps writing the trailer on later turns.
 */
data class Message(
    val id: String,
    val role: Role,
    val content: String,
    val verses: List<Verse> = emptyList(),
    val isStreaming: Boolean = false,
    val isError: Boolean = false,
    val messageId: String = "",
    val feedbackRating: FeedbackRating? = null,
    /** Server-extracted verse citations in English canonical form (e.g. "John 3:16"). */
    val versesCited: List<String> = emptyList(),
    val followUps: List<String> = emptyList(),
    /**
     * Emergency/crisis contacts card shown above this assistant message (BITB-255).
     * Persisted in Room (`crisisJson`) so the card stays attached to the saved turn.
     */
    val crisisResources: CrisisResources? = null,
    /**
     * BITB-320: the reply was cut off (stream dropped before it finished) and the user may tap
     * Continue. Persisted in Room (`interrupted`) so it survives live re-emission and reloads.
     */
    val isInterrupted: Boolean = false,
    /** BITB-398: LLM model from the SSE metadata event. In-memory only (feedback metadata). */
    val model: String? = null,
    /** BITB-398: ms from sending the request to the end of the stream. In-memory only. */
    val responseTimeMs: Int? = null,
    /** BITB-398: session the answer was produced in. In-memory only. */
    val sessionId: String? = null,
) {
    enum class Role { USER, ASSISTANT }
}
