package com.ferovia.app.data.remote.dto

import com.google.gson.annotations.SerializedName

data class LoginRequest(
    val email: String,
    val password: String,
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
    val role: String = "employee",
    val organization: String = "",
    val bio: String = "",
    @SerializedName("is_active") val isActive: Boolean = true,
    @SerializedName("must_change_password") val mustChangePassword: Boolean = false,
    /** Present only in the reply to "add employee" / "reset password"; never stored. */
    @SerializedName("temporary_password") val temporaryPassword: String? = null,
    @SerializedName("date_joined") val dateJoined: String = "",
    @SerializedName("employee_id") val employeeId: String = "",
    val designation: String = "",
    @SerializedName("designation_id") val designationId: Int? = null,
    val permissions: List<String> = emptyList(),
    val department: String = "",
    val phone: String = "",
    @SerializedName("last_login") val lastLogin: String? = null,
    val capabilities: List<String> = emptyList(),
    @SerializedName("batches_created") val batchesCreated: Int = 0,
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
    val phone: String? = null,
    val designation: String? = null,
    val department: String? = null,
)

data class ChangePasswordRequest(
    @SerializedName("old_password") val oldPassword: String,
    @SerializedName("new_password") val newPassword: String,
    @SerializedName("new_password_confirm") val newPasswordConfirm: String,
)

data class AdminUserUpdateRequest(
    val role: String? = null,
    @SerializedName("is_active") val isActive: Boolean? = null,
    @SerializedName("employee_id") val employeeId: String? = null,
)

data class DesignationDto(
    val id: Int = 0,
    val name: String = "",
    val permissions: List<String> = emptyList(),
)

data class PermissionDto(val code: String = "", val label: String = "")

data class PermissionListResponse(val results: List<PermissionDto> = emptyList())

data class PaginatedResponse<T>(
    val count: Int,
    val next: String?,
    val previous: String?,
    val results: List<T>,
)
