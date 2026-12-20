package com.ferovia.app.data.repository

import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.MediaType.Companion.toMediaType
import com.google.gson.Gson
import com.ferovia.app.data.local.TokenDataStore
import com.ferovia.app.data.local.UserSession
import com.ferovia.app.data.remote.FeroviaApiService
import com.ferovia.app.data.remote.dto.AdminUserUpdateRequest
import com.ferovia.app.data.remote.dto.ChangePasswordRequest
import com.ferovia.app.data.remote.dto.LoginRequest
import com.ferovia.app.data.remote.dto.LogoutRequest
import com.ferovia.app.data.remote.dto.ProfileUpdateRequest
import com.ferovia.app.data.remote.dto.UserDto
import kotlinx.coroutines.flow.Flow
import org.json.JSONObject
import retrofit2.Response
import javax.inject.Inject
import javax.inject.Singleton

sealed class ApiResult<out T> {
    data class Success<T>(val data: T) : ApiResult<T>()
    data class Error(val message: String, val code: Int? = null) : ApiResult<Nothing>()
}

@Singleton
class AuthRepository @Inject constructor(
    private val api: FeroviaApiService,
    private val tokenDataStore: TokenDataStore,
) {
    val sessionFlow: Flow<UserSession> = tokenDataStore.sessionFlow

    suspend fun login(email: String, password: String): ApiResult<UserDto> {
        return try {
            val resp = api.login(LoginRequest(email.trim().lowercase(), password))
            if (resp.isSuccessful && resp.body() != null) {
                val body = resp.body()!!
                tokenDataStore.saveAuth(body.access, body.refresh, body.user)
                ApiResult.Success(body.user)
            } else {
                ApiResult.Error(parseError(resp, "Invalid email or password."), resp.code())
            }
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: "Network error while signing in.")
        }
    }

    suspend fun fetchProfile(): ApiResult<UserDto> {
        return try {
            val resp = api.getProfile()
            if (resp.isSuccessful && resp.body() != null) {
                val user = resp.body()!!
                tokenDataStore.updateUser(user)
                ApiResult.Success(user)
            } else {
                ApiResult.Error(parseError(resp, "Failed to load profile."), resp.code())
            }
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: "Network error loading profile.")
        }
    }

    suspend fun updateProfile(
        fullName: String, organization: String, bio: String,
        phone: String? = null, designation: String? = null, department: String? = null,
    ): ApiResult<UserDto> {
        return try {
            val resp = api.updateProfile(
                ProfileUpdateRequest(
                    fullName = fullName.trim(),
                    organization = organization.trim(),
                    bio = bio.trim(),
                    phone = phone?.trim(),
                    designation = designation?.trim(),
                    department = department?.trim(),
                )
            )
            if (resp.isSuccessful) {
                fetchProfile()
            } else {
                ApiResult.Error(parseError(resp, "Failed to update profile."), resp.code())
            }
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: "Network error updating profile.")
        }
    }

    suspend fun changePassword(
        oldPassword: String,
        newPassword: String,
        newPasswordConfirm: String,
    ): ApiResult<String> {
        return try {
            val resp = api.changePassword(
                ChangePasswordRequest(oldPassword, newPassword, newPasswordConfirm)
            )
            if (resp.isSuccessful) {
                ApiResult.Success(resp.body()?.detail ?: "Password updated.")
            } else {
                ApiResult.Error(parseError(resp, "Could not update password."), resp.code())
            }
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: "Network error updating password.")
        }
    }

    suspend fun listUsers(): ApiResult<List<UserDto>> {
        return try {
            val resp = api.listUsers()
            if (resp.isSuccessful && resp.body() != null) {
                ApiResult.Success(resp.body()!!.results)
            } else {
                ApiResult.Error(parseError(resp, "Unable to list users."), resp.code())
            }
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: "Network error listing users.")
        }
    }

    private fun jsonBody(json: String) = json.toRequestBody("application/json".toMediaType())

    private suspend fun <T> adminCall(fallback: String, block: suspend () -> retrofit2.Response<T>): ApiResult<T> =
        try {
            val resp = block()
            val body = resp.body()
            if (resp.isSuccessful && body != null) ApiResult.Success(body) else ApiResult.Error(parseError(resp, fallback), resp.code())
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: fallback)
        }

    suspend fun permissionList() = adminCall("Unable to load permissions.") { api.permissions() }
    suspend fun designations() = adminCall("Unable to load designations.") { api.designations() }
    suspend fun addDesignation(name: String) =
        adminCall("Unable to add the designation.") { api.addDesignation(jsonBody(Gson().toJson(mapOf("name" to name, "permissions" to listOf("batch.view"))))) }
    suspend fun renameDesignation(id: Int, name: String) =
        adminCall("Unable to rename the designation.") { api.saveDesignation(id, jsonBody(Gson().toJson(mapOf("name" to name)))) }
    suspend fun saveDesignationPermissions(id: Int, codes: List<String>) =
        adminCall("Unable to save the permissions.") { api.saveDesignation(id, jsonBody(Gson().toJson(mapOf("permissions" to codes)))) }
    /** designationId null clears the designation (sent as an explicit JSON null). */
    suspend fun assignDesignation(userId: Int, designationId: Int?) =
        adminCall("Unable to save the designation.") { api.updateUserRaw(userId, jsonBody("{\"designation_id\":${designationId ?: "null"}}")) }

    /** designationId null = view-only account. The reply carries the one-time temporary password. */
    suspend fun createEmployee(fullName: String, email: String, phone: String, employeeId: String, designationId: Int?) =
        adminCall("Unable to create the account.") {
            api.createUser(jsonBody(Gson().toJson(mapOf("full_name" to fullName, "email" to email, "phone" to phone,
                "employee_id" to employeeId, "designation_id" to designationId))))
        }
    suspend fun resetPassword(userId: Int) = adminCall("Unable to reset the password.") { api.resetPassword(userId) }
    suspend fun setActive(userId: Int, active: Boolean) =
        adminCall("Unable to change the account.") { api.updateUserRaw(userId, jsonBody("{\"is_active\":$active}")) }

    suspend fun updateEmployeeId(userId: Int, employeeId: String): ApiResult<UserDto> {
        return try {
            val resp = api.updateUser(userId, AdminUserUpdateRequest(employeeId = employeeId.trim()))
            if (resp.isSuccessful && resp.body() != null) ApiResult.Success(resp.body()!!)
            else ApiResult.Error(parseError(resp, "Unable to save employee ID."), resp.code())
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: "Network error saving employee ID.")
        }
    }

    suspend fun updateUserRole(userId: Int, role: String): ApiResult<UserDto> {
        return try {
            val resp = api.updateUser(userId, AdminUserUpdateRequest(role = role))
            if (resp.isSuccessful && resp.body() != null) {
                ApiResult.Success(resp.body()!!)
            } else {
                ApiResult.Error(parseError(resp, "Unable to update user role."), resp.code())
            }
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: "Network error updating role.")
        }
    }

    suspend fun logout() {
        val refresh = tokenDataStore.currentSession().refreshToken
        try {
            if (refresh.isNotBlank()) {
                api.logout(LogoutRequest(refresh))
            }
        } catch (_: Exception) {
            // Always clear local tokens even if server is unreachable
        } finally {
            tokenDataStore.clear()
        }
    }

    companion object {
        fun <T> parseError(response: Response<T>, fallback: String): String {
            val raw = try {
                response.errorBody()?.string()
            } catch (_: Exception) {
                null
            } ?: return fallback
            return try {
                val json = JSONObject(raw)
                when {
                    json.has("detail") -> json.getString("detail")
                    // lifecycle gates ("Cannot move to Running yet: ...") come as {"status": [reason]}: show the reason itself
                    json.optJSONArray("status") != null -> {
                        val arr = json.getJSONArray("status")
                        (0 until arr.length()).joinToString(" ") { arr.getString(it) }
                    }
                    json.keys().hasNext() -> {
                        val firstKey = json.keys().next()
                        val value = json.get(firstKey)
                        "$firstKey: $value"
                    }
                    else -> fallback
                }
            } catch (_: Exception) {
                fallback
            }
        }
    }
}
