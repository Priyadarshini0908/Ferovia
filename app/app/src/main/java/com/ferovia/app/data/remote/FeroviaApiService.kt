package com.ferovia.app.data.remote

import com.ferovia.app.data.remote.dto.AdminUserUpdateRequest
import com.ferovia.app.data.remote.dto.AuthResponse
import com.ferovia.app.data.remote.dto.ChangePasswordRequest
import com.ferovia.app.data.remote.dto.DetailResponse
import com.ferovia.app.data.remote.dto.LoginRequest
import com.ferovia.app.data.remote.dto.LogoutRequest
import com.ferovia.app.data.remote.dto.PaginatedResponse
import com.ferovia.app.data.remote.dto.ProfileUpdateRequest
import com.ferovia.app.data.remote.dto.RegisterRequest
import com.ferovia.app.data.remote.dto.UserDto
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Path

interface FeroviaApiService {
    @POST("api/auth/login/")
    suspend fun login(@Body request: LoginRequest): Response<AuthResponse>

    @POST("api/auth/register/")
    suspend fun register(@Body request: RegisterRequest): Response<AuthResponse>

    @POST("api/auth/logout/")
    suspend fun logout(@Body request: LogoutRequest): Response<DetailResponse>

    @GET("api/auth/profile/")
    suspend fun getProfile(): Response<UserDto>

    @PATCH("api/auth/profile/")
    suspend fun updateProfile(@Body request: ProfileUpdateRequest): Response<ProfileUpdateRequest>

    @POST("api/auth/change-password/")
    suspend fun changePassword(@Body request: ChangePasswordRequest): Response<DetailResponse>

    @GET("api/auth/users/")
    suspend fun listUsers(): Response<PaginatedResponse<UserDto>>

    @PATCH("api/auth/users/{id}/")
    suspend fun updateUser(
        @Path("id") userId: Int,
        @Body request: AdminUserUpdateRequest,
    ): Response<UserDto>
}
