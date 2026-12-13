package com.ferovia.app.ui.screens.profile

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ferovia.app.data.local.TokenDataStore
import com.ferovia.app.data.local.UserSession
import com.ferovia.app.data.remote.dto.DesignationDto
import com.ferovia.app.data.remote.dto.PermissionDto
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.AuthRepository
import com.ferovia.app.ui.components.FeroviaErrorBanner
import com.ferovia.app.ui.components.FeroviaTextField
import com.ferovia.app.ui.theme.NavyBackground
import com.ferovia.app.ui.theme.StatusSuccess
import com.ferovia.app.ui.theme.TealPrimary
import com.ferovia.app.ui.theme.TextMuted
import com.ferovia.app.ui.theme.TextPrimary
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class RolesState(
    val permissions: List<PermissionDto> = emptyList(),
    val designations: List<DesignationDto> = emptyList(),
    val message: String? = null,
    val error: String? = null,
)

@HiltViewModel
class RolesViewModel @Inject constructor(private val repo: AuthRepository, tokens: TokenDataStore) : ViewModel() {
    val session: StateFlow<UserSession> = tokens.sessionFlow.stateIn(viewModelScope, SharingStarted.Eagerly, UserSession())
    private val _s = MutableStateFlow(RolesState())
    val state: StateFlow<RolesState> = _s.asStateFlow()

    fun load() { viewModelScope.launch {
        when (val p = repo.permissionList()) {
            is ApiResult.Success -> _s.update { it.copy(permissions = p.data.results) }
            is ApiResult.Error -> _s.update { it.copy(error = p.message) }
        }
        when (val d = repo.designations()) {
            is ApiResult.Success -> _s.update { it.copy(designations = d.data) }
            is ApiResult.Error -> _s.update { it.copy(error = d.message) }
        }
    } }

    private fun change(done: String, block: suspend () -> ApiResult<*>) { viewModelScope.launch {
        _s.update { it.copy(message = null, error = null) }
        when (val r = block()) {
            is ApiResult.Success -> { _s.update { it.copy(message = done) }; load() }
            is ApiResult.Error -> _s.update { it.copy(error = r.message) }
        }
    } }

    fun rename(id: Int, name: String) = change("Designation renamed.") { repo.renameDesignation(id, name.trim()) }
    fun savePermissions(d: DesignationDto, codes: Set<String>) =
        change("${d.name} saved.") { repo.saveDesignationPermissions(d.id, _s.value.permissions.map { it.code }.filter { it in codes }) }
    fun add(name: String) {
        if (name.isBlank()) _s.update { it.copy(error = "Enter a name.", message = null) } else change("Designation added.") { repo.addDesignation(name.trim()) }
    }
}

/** Admin settings -> Roles & permissions: a checkbox grid of permissions (rows) by designations (columns). */
@Composable
fun RolesScreen(onBack: () -> Unit, vm: RolesViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    val session by vm.session.collectAsStateWithLifecycle()
    val editable = session.isAdmin                         // only Admins change designations (server-enforced)
    val ticked = remember { mutableStateMapOf<Int, Set<String>>() }
    var newName by remember { mutableStateOf("") }
    LaunchedEffect(Unit) { vm.load() }
    LaunchedEffect(s.designations) { s.designations.forEach { ticked[it.id] = it.permissions.toSet() } }

    Column(Modifier.fillMaxSize().background(NavyBackground).verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("Roles & permissions", color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("roles_title_text"))
        OutlinedButton({ onBack() }, Modifier.defaultMinSize(minHeight = 48.dp).testTag("roles_back_btn")) { Text("Back", color = TealPrimary) }
        Text("An Employee can do what their designation is ticked for. Admin accounts can always do everything.", color = TextMuted)
        s.error?.let { FeroviaErrorBanner(it, "roles_error_banner") }
        s.message?.let { Text(it, color = StatusSuccess, modifier = Modifier.testTag("roles_saved_text")) }

        Column(Modifier.horizontalScroll(rememberScrollState()).testTag("roles_table")) {
            Row(verticalAlignment = Alignment.Bottom) {
                Text("Permission", Modifier.width(180.dp), color = TextMuted)
                s.designations.forEach { d ->
                    Column(Modifier.width(150.dp).padding(end = 6.dp)) {
                        var name by remember(d.name) { mutableStateOf(d.name) }
                        FeroviaTextField(name, { name = it }, "Name", "roles_${d.id}_name_input", enabled = editable)
                        if (editable) OutlinedButton({ vm.rename(d.id, name) }, Modifier.fillMaxWidth().testTag("roles_${d.id}_rename_btn")) { Text("Rename", color = TealPrimary) }
                    }
                }
            }
            s.permissions.forEach { p ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.width(180.dp).padding(vertical = 4.dp)) {
                        Text(p.label, color = TextPrimary, style = MaterialTheme.typography.bodySmall)
                        Text(p.code, color = TextMuted, style = MaterialTheme.typography.labelSmall)
                    }
                    s.designations.forEach { d ->
                        Row(Modifier.width(150.dp), horizontalArrangement = Arrangement.Center) {
                            val now = ticked[d.id] ?: emptySet()
                            Checkbox(checked = p.code in now, enabled = editable,
                                onCheckedChange = { on -> ticked[d.id] = if (on) now + p.code else now - p.code },
                                modifier = Modifier.testTag("roles_${d.id}_${p.code}_checkbox"))
                        }
                    }
                }
            }
            if (editable) Row {
                Text("", Modifier.width(180.dp))
                s.designations.forEach { d ->
                    OutlinedButton({ vm.savePermissions(d, ticked[d.id] ?: emptySet()) }, Modifier.width(150.dp).padding(end = 6.dp).testTag("roles_${d.id}_save_btn")) {
                        Text("Save", color = TealPrimary)
                    }
                }
            }
        }
        if (editable) {
            FeroviaTextField(newName, { newName = it }, "New designation name", "roles_new_name_input")
            OutlinedButton({ vm.add(newName); newName = "" }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("roles_add_btn")) {
                Text("Add designation", color = TealPrimary)
            }
        }
    }
}
