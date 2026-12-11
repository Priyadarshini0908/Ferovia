package com.ferovia.app.ui.screens.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.AuthRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class AuthUiState(
    val isLoading: Boolean = false,
    val error: String? = null,
    val authenticated: Boolean = false,
)

@HiltViewModel
class AuthViewModel @Inject constructor(
    private val authRepository: AuthRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(AuthUiState())
    val uiState: StateFlow<AuthUiState> = _uiState.asStateFlow()

    fun clearError() {
        _uiState.update { it.copy(error = null) }
    }

    fun login(email: String, password: String) {
        val trimmedEmail = email.trim()
        if (trimmedEmail.isEmpty() || !trimmedEmail.contains("@")) {
            _uiState.update { it.copy(error = "Please enter a valid email address.") }
            return
        }
        if (password.isEmpty()) {
            _uiState.update { it.copy(error = "Password is required.") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, error = null) }
            when (val res = authRepository.login(trimmedEmail, password)) {
                is ApiResult.Success -> _uiState.update {
                    it.copy(isLoading = false, authenticated = true, error = null)
                }
                is ApiResult.Error -> _uiState.update {
                    it.copy(isLoading = false, error = res.message)
                }
            }
        }
    }

    fun register(
        email: String,
        fullName: String,
        organization: String,
        password: String,
        passwordConfirm: String,
    ) {
        val trimmedEmail = email.trim()
        if (trimmedEmail.isEmpty() || !trimmedEmail.contains("@")) {
            _uiState.update { it.copy(error = "Please enter a valid email address.") }
            return
        }
        if (fullName.trim().isEmpty()) {
            _uiState.update { it.copy(error = "Full name is required.") }
            return
        }
        if (password.length < 8) {
            _uiState.update { it.copy(error = "Password must be at least 8 characters.") }
            return
        }
        if (password != passwordConfirm) {
            _uiState.update { it.copy(error = "Passwords do not match.") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, error = null) }
            when (val res = authRepository.register(trimmedEmail, fullName, organization, password, passwordConfirm)) {
                is ApiResult.Success -> _uiState.update {
                    it.copy(isLoading = false, authenticated = true, error = null)
                }
                is ApiResult.Error -> _uiState.update {
                    it.copy(isLoading = false, error = res.message)
                }
            }
        }
    }
}
