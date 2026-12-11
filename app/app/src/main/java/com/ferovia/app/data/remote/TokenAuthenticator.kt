package com.ferovia.app.data.remote

import com.ferovia.app.data.local.TokenDataStore
import com.ferovia.app.data.remote.dto.RefreshRequest
import kotlinx.coroutines.runBlocking
import okhttp3.Authenticator
import okhttp3.Request
import okhttp3.Response
import okhttp3.Route
import javax.inject.Inject

class TokenAuthenticator @Inject constructor(
    private val tokenDataStore: TokenDataStore,
    private val refreshApiService: RefreshApiService,
) : Authenticator {

    private val lock = Any()

    override fun authenticate(route: Route?, response: Response): Request? {
        // Avoid infinite retry loops on repeated 401s
        if (responseCount(response) >= 2) {
            return null
        }

        val failedToken = response.request.header("Authorization")?.removePrefix("Bearer ")?.trim().orEmpty()

        synchronized(lock) {
            val current = runBlocking { tokenDataStore.currentSession() }
            if (current.refreshToken.isBlank()) {
                return null
            }

            // Another concurrent request already refreshed the access token
            if (current.accessToken.isNotBlank() && current.accessToken != failedToken) {
                return response.request.newBuilder()
                    .header("Authorization", "Bearer ${current.accessToken}")
                    .build()
            }

            val refreshCall = refreshApiService.refreshToken(RefreshRequest(current.refreshToken))
            val refreshResp = try {
                refreshCall.execute()
            } catch (_: Exception) {
                return null
            }

            if (refreshResp.isSuccessful) {
                val body = refreshResp.body() ?: return null
                val newRefresh = body.refresh ?: current.refreshToken
                runBlocking {
                    tokenDataStore.updateTokens(body.access, newRefresh)
                }
                return response.request.newBuilder()
                    .header("Authorization", "Bearer ${body.access}")
                    .build()
            } else {
                runBlocking {
                    tokenDataStore.clear()
                }
                return null
            }
        }
    }

    private fun responseCount(response: Response): Int {
        var count = 1
        var prior = response.priorResponse
        while (prior != null) {
            count++
            prior = prior.priorResponse
        }
        return count
    }
}
