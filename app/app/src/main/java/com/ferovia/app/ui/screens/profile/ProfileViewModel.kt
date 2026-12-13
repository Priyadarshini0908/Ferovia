package com.ferovia.app.ui.screens.profile

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.ferovia.app.data.local.UserSession
import com.ferovia.app.data.remote.dto.UserDto
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.AuthRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class ProfileUiState(
    val isLoading: Boolean = false,      // a Save / Change-password action is running
    val refreshing: Boolean = false,     // background profile fetch (must NOT disable the buttons)
    val statusMessage: String? = null,
    val error: String? = null,
    val managedUsers: List<UserDto> = emptyList(),
    val me: UserDto? = null,
    val designations: List<com.ferovia.app.data.remote.dto.DesignationDto> = emptyList(),
    val addError: String? = null,
    val adding: Boolean = false,
    val addOpen: Boolean = false,
    /** Email to temporary password, held in memory only until the dialog is closed. */
    val temporary: Pair<String, String>? = null,
)

@HiltViewModel
class ProfileViewModel @Inject constructor(
    private val authRepository: AuthRepository,
) : ViewModel() {

    val session: StateFlow<UserSession> = authRepository.sessionFlow.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5000),
        initialValue = UserSession(),
    )

    private val _uiState = MutableStateFlow(ProfileUiState())
    val uiState: StateFlow<ProfileUiState> = _uiState.asStateFlow()

    fun refreshProfile() {
        viewModelScope.launch {
            _uiState.update { it.copy(refreshing = true) }
            when (val res = authRepository.fetchProfile()) {
                is ApiResult.Success -> {
                    _uiState.update { it.copy(refreshing = false, me = res.data) }
                    if (com.ferovia.app.ui.RolePolicy.canManageUsers(res.data.permissions.toSet())) {
                        loadManagedUsers()
                    }
                }
                is ApiResult.Error -> _uiState.update {
                    it.copy(refreshing = false, error = res.message)
                }
            }
        }
    }

    fun clearMessages() = _uiState.update { it.copy(error = null, statusMessage = null) }

    fun updateProfile(fullName: String, organization: String, bio: String, phone: String = "", designation: String = "", department: String = "") {
        if (fullName.trim().isEmpty()) {
            _uiState.update { it.copy(error = "Full name cannot be blank.", statusMessage = null) }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, error = null, statusMessage = null) }
            when (val res = authRepository.updateProfile(fullName, organization, bio, phone, designation, department)) {
                is ApiResult.Success -> {
                    // show the new values at once: the server's answer is the fresh profile, then reload it (and the admin Users list)
                    _uiState.update { it.copy(isLoading = false, statusMessage = "Profile saved.", me = res.data) }
                    refreshProfile()
                }
                is ApiResult.Error -> _uiState.update {
                    it.copy(isLoading = false, error = res.message)
                }
            }
        }
    }

    fun changePassword(oldPassword: String, newPassword: String, confirmPassword: String) {
        if (oldPassword.isEmpty() || newPassword.length < 8) {
            _uiState.update {
                it.copy(error = "Provide current password and new password (8+ chars).", statusMessage = null)
            }
            return
        }
        if (newPassword != confirmPassword) {
            _uiState.update { it.copy(error = "New passwords do not match.", statusMessage = null) }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, error = null, statusMessage = null) }
            when (val res = authRepository.changePassword(oldPassword, newPassword, confirmPassword)) {
                is ApiResult.Success -> _uiState.update {
                    it.copy(isLoading = false, statusMessage = res.data)
                }
                is ApiResult.Error -> _uiState.update {
                    it.copy(isLoading = false, error = res.message)
                }
            }
        }
    }

    fun loadManagedUsers() {
        viewModelScope.launch {
            (authRepository.designations() as? ApiResult.Success)?.let { r -> _uiState.update { it.copy(designations = r.data) } }
            when (val res = authRepository.listUsers()) {
                is ApiResult.Success -> _uiState.update { it.copy(managedUsers = res.data) }
                is ApiResult.Error -> _uiState.update { it.copy(error = res.message) }
            }
        }
    }

    fun saveEmployeeId(userId: Int, employeeId: String) {
        viewModelScope.launch {
            when (val res = authRepository.updateEmployeeId(userId, employeeId)) {
                is ApiResult.Success -> _uiState.update { st ->
                    st.copy(statusMessage = "Employee ID saved.", managedUsers = st.managedUsers.map { if (it.id == userId) res.data else it })
                }
                is ApiResult.Error -> _uiState.update { it.copy(error = res.message) }
            }
        }
    }

    fun openAddEmployee() = _uiState.update { it.copy(addOpen = true, addError = null) }
    fun closeAddEmployee() = _uiState.update { it.copy(addOpen = false, addError = null) }
    fun dismissTemporaryPassword() = _uiState.update { it.copy(temporary = null) }

    fun addEmployee(fullName: String, email: String, phone: String, employeeId: String, designationId: Int?) {
        if (_uiState.value.adding) return
        if (fullName.isBlank() || !email.contains("@")) {
            _uiState.update { it.copy(addError = "Enter the full name and a valid email address.") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(adding = true, addError = null) }
            when (val res = authRepository.createEmployee(fullName.trim(), email.trim(), phone.trim(), employeeId.trim(), designationId)) {
                is ApiResult.Success -> {
                    _uiState.update { it.copy(adding = false, addOpen = false, temporary = res.data.email to res.data.temporaryPassword.orEmpty()) }
                    loadManagedUsers()
                }
                is ApiResult.Error -> _uiState.update { it.copy(adding = false, addError = res.message) }
            }
        }
    }

    fun resetPassword(userId: Int) {
        viewModelScope.launch {
            when (val res = authRepository.resetPassword(userId)) {
                is ApiResult.Success -> _uiState.update { it.copy(temporary = res.data.email to res.data.temporaryPassword.orEmpty()) }
                is ApiResult.Error -> _uiState.update { it.copy(error = res.message) }
            }
        }
    }

    fun setActive(userId: Int, active: Boolean) {
        viewModelScope.launch {
            when (val res = authRepository.setActive(userId, active)) {
                is ApiResult.Success -> _uiState.update { st ->
                    st.copy(statusMessage = if (active) "Account reactivated." else "Account deactivated.",
                        managedUsers = st.managedUsers.map { if (it.id == userId) res.data else it })
                }
                is ApiResult.Error -> _uiState.update { it.copy(error = res.message) }
            }
        }
    }

    fun assignDesignation(userId: Int, designationId: Int?) {
        viewModelScope.launch {
            when (val res = authRepository.assignDesignation(userId, designationId)) {
                is ApiResult.Success -> _uiState.update { st ->
                    st.copy(statusMessage = "Designation saved.", managedUsers = st.managedUsers.map { if (it.id == userId) res.data else it })
                }
                is ApiResult.Error -> _uiState.update { it.copy(error = res.message) }
            }
        }
    }

    fun updateUserRole(userId: Int, role: String) {
        viewModelScope.launch {
            when (val res = authRepository.updateUserRole(userId, role)) {
                is ApiResult.Success -> {
                    _uiState.update { state ->
                        state.copy(
                            statusMessage = "Updated role for ${res.data.email} to ${res.data.role}.",
                            managedUsers = state.managedUsers.map { if (it.id == userId) res.data else it },
                        )
                    }
                }
                is ApiResult.Error -> _uiState.update { it.copy(error = res.message) }
            }
        }
    }

    fun logout(onLoggedOut: () -> Unit) {
        viewModelScope.launch {
            authRepository.logout()
            onLoggedOut()
        }
    }
}
