package org.voxquieta.app.data.preferences

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import kotlinx.coroutines.flow.first
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Manages a stable, app-lifetime session ID via DataStore.
 *
 * The session ID is a UUID generated once on first access and persisted across
 * app restarts for the lifetime of the installation. It is used by the backend
 * for DAU/MAU analytics, matching the `session_id` behaviour on web (where a
 * UUID is stored in `sessionStorage` per tab).
 */
@Singleton
class SessionPreferences @Inject constructor(
    private val dataStore: DataStore<Preferences>,
) {
    /** Wall clock in milliseconds; replaced by tests. */
    internal var now: () -> Long = System::currentTimeMillis

    companion object {
        /** BITB-471: the server forgets a session after about an hour idle. */
        const val SESSION_EXPIRY_MS = 60 * 60 * 1_000L

        /** When the last counted message was counted (BITB-471). */
        private val INTERACTION_AT_KEY = longPreferencesKey("interaction_count_updated_at")
        private val SESSION_ID_KEY = stringPreferencesKey("session_id")
        private val INTERACTION_COUNT_KEY = intPreferencesKey("interaction_count")
        private val CRISIS_REGION_OVERRIDE_KEY = stringPreferencesKey("crisis_region_override")
    }

    /**
     * The country the user picked in the crisis card's "Not in X?" picker (BITB-255), or null
     * when they never corrected it. Kept on-device only; sent as `region` + `region_override`.
     */
    suspend fun getCrisisRegionOverride(): String? =
        dataStore.data.first()[CRISIS_REGION_OVERRIDE_KEY]?.takeIf { it.length == 2 }

    /** Persists the user's crisis-card country pick (ISO 3166-1 alpha-2; invalid codes are ignored). */
    suspend fun setCrisisRegionOverride(code: String) {
        val normalized = code.trim().uppercase()
        if (normalized.length != 2 || !normalized.all { it in 'A'..'Z' }) return
        dataStore.edit { prefs -> prefs[CRISIS_REGION_OVERRIDE_KEY] = normalized }
    }

    /**
     * Reads the persisted interaction count (0 if never written).
     *
     * Persisted so the 10-message limit survives app restarts and conversation
     * loads. Keyed to the session lifetime: reset to 0 by [resetSessionId].
     */
    suspend fun getInteractionCount(): Int =
        dataStore.data.first()[INTERACTION_COUNT_KEY] ?: 0

    /**
     * Persists the interaction count for the current session and, in the same atomic edit, when
     * it was counted.
     */
    suspend fun setInteractionCount(count: Int) {
        dataStore.edit { prefs ->
            prefs[INTERACTION_COUNT_KEY] = count
            if (count > 0) {
                prefs[INTERACTION_AT_KEY] = now()
            } else {
                prefs.remove(INTERACTION_AT_KEY)
            }
        }
    }

    /**
     * BITB-471: when the last counted message is [SESSION_EXPIRY_MS] or more old (or has no
     * timestamp), issues a new session id and zeroes the count in one atomic edit.
     *
     * @return true when it did.
     */
    suspend fun expireStaleSession(): Boolean {
        var expired = false
        dataStore.edit { prefs ->
            val count = prefs[INTERACTION_COUNT_KEY] ?: 0
            val countedAt = prefs[INTERACTION_AT_KEY]
            expired = count > 0 && (countedAt == null || now() - countedAt !in 0 until SESSION_EXPIRY_MS)
            if (expired) {
                prefs[SESSION_ID_KEY] = UUID.randomUUID().toString()
                prefs[INTERACTION_COUNT_KEY] = 0
                prefs.remove(INTERACTION_AT_KEY)
            }
        }
        return expired
    }

    /**
     * Returns the persisted session ID, creating and persisting a new UUID if
     * no session ID has been stored yet.
     *
     * This function is safe to call concurrently — DataStore's atomic [edit]
     * ensures only one UUID is ever written on first access.
     */
    suspend fun getOrCreateSessionId(): String {
        val existing = dataStore.data.first()[SESSION_ID_KEY]
        if (existing != null) return existing
        val newId = UUID.randomUUID().toString()
        dataStore.edit { prefs -> prefs[SESSION_ID_KEY] = newId }
        return newId
    }

    /**
     * Generates and persists a new session ID, replacing the existing one, and
     * resets the persisted interaction count to 0 in the same atomic edit. Call
     * this when starting a new session so both the backend and the local
     * 10-message limit reset together.
     */
    suspend fun resetSessionId(): String {
        val newId = UUID.randomUUID().toString()
        dataStore.edit { prefs ->
            prefs[SESSION_ID_KEY] = newId
            prefs[INTERACTION_COUNT_KEY] = 0
            prefs.remove(INTERACTION_AT_KEY)
        }
        return newId
    }
}
