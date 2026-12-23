package org.voxquieta.app.domain.repositories

import org.voxquieta.app.domain.models.ChatRequest
import org.voxquieta.app.domain.models.Conversation
import org.voxquieta.app.domain.models.FeedbackRating
import org.voxquieta.app.domain.models.FinalizeRequest
import org.voxquieta.app.domain.models.FinalizeResult
import org.voxquieta.app.domain.models.Message
import org.voxquieta.app.domain.models.StreamChunk
import kotlinx.coroutines.flow.Flow

interface ChatRepository {
    /**
     * Send a message and receive a cold [Flow] of [StreamChunk]s.
     * The flow completes after the chunk with [StreamChunk.done] == true is emitted.
     */
    fun chatStream(request: ChatRequest): Flow<StreamChunk>

    /**
     * BITB-320: recover chips and cited verses for a reply whose stream ended without a
     * `completion` event. Throws on network/HTTP failure; the caller decides about retries.
     */
    suspend fun finalizeMessage(request: FinalizeRequest): FinalizeResult

    // ── Persistence ───────────────────────────────────────────────────────────

    /** Observe all conversations ordered by most-recently updated first. */
    fun observeConversations(): Flow<List<Conversation>>

    /** Observe the ordered list of messages belonging to [conversationId]. */
    fun observeMessages(conversationId: String): Flow<List<Message>>

    /** Persist a single [message] into [conversationId]. */
    suspend fun saveMessage(conversationId: String, message: Message)

    /**
     * Create and persist a new [Conversation].
     *
     * @param id   A pre-generated UUID.
     * @param title First user message, will be truncated to 60 characters.
     */
    suspend fun createConversation(id: String, title: String): Conversation

    /**
     * Update the `updatedAt` timestamp on an existing conversation so it
     * bubbles to the top of the list after new messages arrive.
     */
    suspend fun touchConversation(conversationId: String)

    /** Delete a single conversation and all its messages (CASCADE). */
    suspend fun deleteConversation(conversationId: String)

    /** Delete every conversation and all messages. */
    suspend fun clearAllConversations()

    /**
     * Submit thumbs-up / thumbs-down feedback for a finished assistant message.
     *
     * Best-effort: network errors are silently swallowed so a transient failure
     * never surfaces a disruptive error to the user.
     *
     * @param messageId Backend-assigned UUID from the SSE metadata event.
     * @param rating    [FeedbackRating.POSITIVE] or [FeedbackRating.NEGATIVE].
     * @param userMessage   The user's original question (provides context).
     * @param assistantResponse The assistant's reply text (provides context).
     * @param comment Optional free-text comment the user added (thumbs-down).
     * @param reason Optional category chip the user selected on thumbs-down
     *   (e.g. "inaccurate", "unhelpful", "wrong_verse", "tone", "other").
     * @param versesCited Verse references the answer cited (BITB-398); null/empty when none.
     * @param modelUsed LLM model that produced the answer, from the SSE metadata event.
     * @param responseTimeMs Wall-clock time to generate the answer, in milliseconds.
     * @param sessionId Session the answer was produced in.
     */
    suspend fun submitFeedback(
        messageId: String,
        rating: FeedbackRating,
        userMessage: String = "",
        assistantResponse: String = "",
        comment: String? = null,
        reason: String? = null,
        versesCited: List<String>? = null,
        modelUsed: String? = null,
        responseTimeMs: Int? = null,
        sessionId: String? = null,
    )
}
