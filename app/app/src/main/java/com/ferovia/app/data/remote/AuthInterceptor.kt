package com.ferovia.app.data.remote

import com.ferovia.app.data.local.TokenDataStore
import kotlinx.coroutines.runBlocking
import okhttp3.Interceptor
import okhttp3.Response
import javax.inject.Inject

class AuthInterceptor @Inject constructor(
    private val tokenDataStore: TokenDataStore,
) : Interceptor {

    override fun intercept(chain: Interceptor.Chain): Response {
        val original = chain.request()
        val path = original.url.encodedPath
        if (path.endsWith("/auth/login/") || path.endsWith("/auth/register/") || path.endsWith("/auth/refresh/")) {
            return chain.proceed(original)
        }
        val token = runBlocking { tokenDataStore.currentSession().accessToken }
        if (token.isBlank()) {
            return chain.proceed(original)
        }
        val authorized = original.newBuilder()
            .header("Authorization", "Bearer $token")
            .build()
        return chain.proceed(authorized)
    }
}
