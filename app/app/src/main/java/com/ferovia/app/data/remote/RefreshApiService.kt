package com.ferovia.app.data.remote

import com.ferovia.app.data.remote.dto.RefreshRequest
import com.ferovia.app.data.remote.dto.RefreshResponse
import retrofit2.Call
import retrofit2.http.Body
import retrofit2.http.POST

interface RefreshApiService {
    @POST("api/auth/refresh/")
    fun refreshToken(@Body request: RefreshRequest): Call<RefreshResponse>
}
