package com.ferovia.app.data.local

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.ferovia.app.data.remote.dto.UserDto
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import javax.inject.Inject
import javax.inject.Singleton

private val Context.authDataStore: DataStore<Preferences> by preferencesDataStore(name = "ferovia_auth")

data class UserSession(
    val accessToken: String = "",
    val refreshToken: String = "",
    val userId: Int = 0,
    val email: String = "",
    val fullName: String = "",
    val role: String = "employee",
    val designation: String = "",
    val permissions: Set<String> = emptySet(),
    val mustChangePassword: Boolean = false,
    val organization: String = "",
    val bio: String = "",
) {
    val isLoggedIn: Boolean get() = accessToken.isNotBlank() && refreshToken.isNotBlank()
    val isAdmin: Boolean get() = role == "admin"
    val title: String get() = com.ferovia.app.ui.RolePolicy.title(designation, role)
    fun can(code: String): Boolean = code in permissions
}

@Singleton
class TokenDataStore @Inject constructor(
    @ApplicationContext private val context: Context,
) {
    private object Keys {
        val ACCESS = stringPreferencesKey("access_token")
        val REFRESH = stringPreferencesKey("refresh_token")
        val USER_ID = stringPreferencesKey("user_id")
        val EMAIL = stringPreferencesKey("user_email")
        val FULL_NAME = stringPreferencesKey("user_full_name")
        val ROLE = stringPreferencesKey("user_role")
        val DESIGNATION = stringPreferencesKey("user_designation")
        val PERMISSIONS = stringPreferencesKey("user_permissions")
        val MUST_CHANGE = stringPreferencesKey("user_must_change_password")
        val ORGANIZATION = stringPreferencesKey("user_organization")
        val BIO = stringPreferencesKey("user_bio")
    }

    val sessionFlow: Flow<UserSession> = context.authDataStore.data.map { prefs ->
        UserSession(
            accessToken = prefs[Keys.ACCESS] ?: "",
            refreshToken = prefs[Keys.REFRESH] ?: "",
            userId = prefs[Keys.USER_ID]?.toIntOrNull() ?: 0,
            email = prefs[Keys.EMAIL] ?: "",
            fullName = prefs[Keys.FULL_NAME] ?: "",
            role = prefs[Keys.ROLE] ?: "employee",
            designation = prefs[Keys.DESIGNATION] ?: "",
            permissions = prefs[Keys.PERMISSIONS].orEmpty().split(",").filter { it.isNotBlank() }.toSet(),
            mustChangePassword = prefs[Keys.MUST_CHANGE] == "true",
            organization = prefs[Keys.ORGANIZATION] ?: "",
            bio = prefs[Keys.BIO] ?: "",
        )
    }

    suspend fun currentSession(): UserSession = sessionFlow.first()

    suspend fun saveAuth(access: String, refresh: String, user: UserDto) {
        context.authDataStore.edit { prefs ->
            prefs[Keys.ACCESS] = access
            prefs[Keys.REFRESH] = refresh
            prefs[Keys.USER_ID] = user.id.toString()
            prefs[Keys.EMAIL] = user.email
            prefs[Keys.FULL_NAME] = user.fullName
            prefs[Keys.ROLE] = user.role
            prefs[Keys.DESIGNATION] = user.designation
            prefs[Keys.PERMISSIONS] = user.permissions.joinToString(",")
            prefs[Keys.MUST_CHANGE] = user.mustChangePassword.toString()
            prefs[Keys.ORGANIZATION] = user.organization
            prefs[Keys.BIO] = user.bio
        }
    }

    suspend fun updateTokens(access: String, refresh: String) {
        context.authDataStore.edit { prefs ->
            prefs[Keys.ACCESS] = access
            prefs[Keys.REFRESH] = refresh
        }
    }

    suspend fun updateUser(user: UserDto) {
        context.authDataStore.edit { prefs ->
            val current = prefs[Keys.USER_ID]
            if (current != null && current != user.id.toString()) return@edit   // late reply for a previously signed-in account
            prefs[Keys.USER_ID] = user.id.toString()
            prefs[Keys.EMAIL] = user.email
            prefs[Keys.FULL_NAME] = user.fullName
            prefs[Keys.ROLE] = user.role
            prefs[Keys.DESIGNATION] = user.designation
            prefs[Keys.PERMISSIONS] = user.permissions.joinToString(",")
            prefs[Keys.MUST_CHANGE] = user.mustChangePassword.toString()
            prefs[Keys.ORGANIZATION] = user.organization
            prefs[Keys.BIO] = user.bio
        }
    }

    suspend fun clear() {
        java.io.File(context.filesDir, "api_cache").deleteRecursively()
        context.authDataStore.edit { it.clear() }
    }
}
