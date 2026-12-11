package com.ferovia.app.data.remote.dto

import com.google.gson.annotations.SerializedName

data class LoginRequest(
    val email: String,
    val password: String,
)

data class RegisterRequest(
    val email: String,
    @SerializedName("full_name") val fullName: String,
    val organization: String,
    val password: String,
    @SerializedName("password_confirm") val passwordConfirm: String,
)

data class RefreshRequest(
    val refresh: String,
)

data class RefreshResponse(
    val access: String,
    val refresh: String? = null,
)

data class LogoutRequest(
    val refresh: String,
)

data class DetailResponse(
    val detail: String,
)

data class UserDto(
    val id: Int,
    val email: String,
    @SerializedName("full_name") val fullName: String = "",
    val role: String = "viewer",
    val organization: String = "",
    val bio: String = "",
    @SerializedName("is_active") val isActive: Boolean = true,
    @SerializedName("date_joined") val dateJoined: String = "",
)

data class AuthResponse(
    val user: UserDto,
    val access: String,
    val refresh: String,
)

data class ProfileUpdateRequest(
    @SerializedName("full_name") val fullName: String,
    val organization: String,
    val bio: String,
)

data class ChangePasswordRequest(
    @SerializedName("old_password") val oldPassword: String,
    @SerializedName("new_password") val newPassword: String,
    @SerializedName("new_password_confirm") val newPasswordConfirm: String,
)

data class AdminUserUpdateRequest(
    val role: String? = null,
    @SerializedName("is_active") val isActive: Boolean? = null,
)

data class PaginatedResponse<T>(
    val count: Int,
    val next: String?,
    val previous: String?,
    val results: List<T>,
)
