package com.ferovia.app.ui.screens.auth

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.AuthRepository
import com.ferovia.app.ui.PasswordRules
import com.ferovia.app.ui.components.FeroviaErrorBanner
import com.ferovia.app.ui.components.FeroviaPrimaryButton
import com.ferovia.app.ui.components.FeroviaTextField
import com.ferovia.app.ui.theme.NavyBackground
import com.ferovia.app.ui.theme.TealPrimary
import com.ferovia.app.ui.theme.TextMuted
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class SetPasswordState(val busy: Boolean = false, val error: String? = null)

@HiltViewModel
class SetPasswordViewModel @Inject constructor(private val repo: AuthRepository) : ViewModel() {
    private val _s = MutableStateFlow(SetPasswordState())
    val state: StateFlow<SetPasswordState> = _s.asStateFlow()

    fun save(old: String, new: String, confirm: String) {
        val problem = PasswordRules.problem(new, confirm)
        if (problem != null) { _s.update { it.copy(error = problem) }; return }
        viewModelScope.launch {
            _s.update { SetPasswordState(busy = true) }
            when (val r = repo.changePassword(old, new, confirm)) {
                // the refreshed profile clears the flag, which brings up the app
                is ApiResult.Success -> (repo.fetchProfile() as? ApiResult.Error).let { e -> _s.update { SetPasswordState(error = e?.message) } }
                is ApiResult.Error -> _s.update { SetPasswordState(error = r.message) }
            }
        }
    }

    fun logout() { viewModelScope.launch { repo.logout() } }
}

/** Forced first step for an account that still has a temporary password. */
@Composable
fun SetPasswordScreen(vm: SetPasswordViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    var old by remember { mutableStateOf("") }
    var new by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().background(NavyBackground).safeDrawingPadding().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Set a new password", color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("set_password_title_text"))
        Text("You signed in with a temporary password. Choose your own before continuing.", color = TextMuted)
        s.error?.let { FeroviaErrorBanner(it, "set_password_error_banner") }
        FeroviaTextField(old, { old = it }, "Temporary password", "set_password_old_input", isPassword = true, keyboardType = KeyboardType.Password)
        FeroviaTextField(new, { new = it }, "New password", "set_password_new_input", isPassword = true, keyboardType = KeyboardType.Password)
        FeroviaTextField(confirm, { confirm = it }, "Confirm new password", "set_password_confirm_input", isPassword = true, keyboardType = KeyboardType.Password)
        Text(PasswordRules.HINT, color = TextMuted)
        FeroviaPrimaryButton("Save password", "set_password_save_btn", { vm.save(old, new, confirm) }, loading = s.busy)
        OutlinedButton({ vm.logout() }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("set_password_logout_btn")) { Text("Log out", color = TealPrimary) }
    }
}
