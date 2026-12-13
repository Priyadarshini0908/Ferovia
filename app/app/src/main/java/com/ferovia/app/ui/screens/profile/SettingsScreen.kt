package com.ferovia.app.ui.screens.profile

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.ferovia.app.ui.components.FeroviaErrorBanner
import com.ferovia.app.ui.components.FeroviaPrimaryButton
import com.ferovia.app.ui.components.FeroviaRoleBadge
import com.ferovia.app.ui.components.FeroviaTextField
import com.ferovia.app.ui.theme.NavyBackground
import com.ferovia.app.ui.theme.NavySurface
import com.ferovia.app.ui.theme.StatusSuccess
import com.ferovia.app.ui.theme.TealPrimary
import com.ferovia.app.ui.theme.TextSecondary

/** The gear on Profile: accounts, roles and organism presets (only what this account may manage). */
@Composable
fun SettingsScreen(
    onBack: () -> Unit,
    onEditOrganisms: () -> Unit,
    onRoles: () -> Unit,
    viewModel: ProfileViewModel = hiltViewModel(),
) {
    val session by viewModel.session.collectAsStateWithLifecycle()
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { viewModel.refreshProfile() }
    com.ferovia.app.ui.components.LivePoll { viewModel.refreshProfile() }
    val scroll = rememberScrollState()
    LaunchedEffect(uiState.error, uiState.statusMessage) {
        if (uiState.error != null || uiState.statusMessage != null) scroll.animateScrollTo(0)
    }

    Column(
        verticalArrangement = Arrangement.spacedBy(16.dp),
        modifier = Modifier.fillMaxSize().background(NavyBackground).verticalScroll(scroll).padding(16.dp),
    ) {
        com.ferovia.app.ui.components.AppTopBar()
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("Settings", style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("settings_title_text"))
            OutlinedButton(onBack, Modifier.defaultMinSize(minHeight = 48.dp).testTag("settings_back_btn")) { Text("Back", color = TealPrimary) }
        }
        if (uiState.refreshing) {
            androidx.compose.material3.LinearProgressIndicator(color = TealPrimary, modifier = Modifier.fillMaxWidth().testTag("settings_loading_indicator"))
        }
        uiState.error?.let { FeroviaErrorBanner(message = it, tag = "profile_error_banner") }
        uiState.statusMessage?.let {
            Text(it, color = StatusSuccess, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.testTag("profile_status_text"))
        }

        if (com.ferovia.app.ui.RolePolicy.canManageUsers(session.permissions) && uiState.managedUsers.isNotEmpty()) {
            Card(
                colors = CardDefaults.cardColors(containerColor = NavySurface),
                shape = RoundedCornerShape(16.dp),
                modifier = Modifier.fillMaxWidth().testTag("profile_admin_users_card"),
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.padding(16.dp)) {
                    Text(text = "Admin settings: users", style = MaterialTheme.typography.titleMedium)
                    FeroviaPrimaryButton("Add employee", "profile_add_employee_btn", { viewModel.openAddEmployee() })
                    OutlinedButton({ onRoles() }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("profile_roles_btn")) {
                        Text("Roles & permissions", color = TealPrimary)
                    }
                    uiState.managedUsers.forEachIndexed { idx, user ->
                        var eid by remember(user.employeeId) { mutableStateOf(user.employeeId) }
                        Column(Modifier.fillMaxWidth().testTag("profile_user_${idx}_card"), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                                Text(user.fullName.ifBlank { user.email }, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f).testTag("profile_user_${idx}_name_text"))
                                FeroviaRoleBadge(com.ferovia.app.ui.RolePolicy.title(user.designation, user.role), "profile_user_${idx}_role_badge")
                            }
                            Text(user.email, color = TextSecondary, style = MaterialTheme.typography.bodySmall)
                            Text("${com.ferovia.app.ui.RolePolicy.title(user.designation, user.role)} · ${user.department.ifBlank { "–" }} · ${user.phone.ifBlank { "–" }}", color = TextSecondary,
                                style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("profile_user_${idx}_details_text"))
                            Text("Joined ${shortDate(user.dateJoined, "–")} · last login ${shortDate(user.lastLogin, "Never")} · ${if (user.isActive) "active" else "inactive"}",
                                color = TextSecondary, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("profile_user_${idx}_login_text"))
                            if (user.role != "admin") {
                                com.ferovia.app.ui.components.FeroviaDropdown("Designation", user.designationId?.toString() ?: "",
                                    listOf("" to "No designation") + uiState.designations.map { it.id.toString() to it.name },
                                    "profile_user_${idx}_designation_dropdown", { viewModel.assignDesignation(user.id, it.toIntOrNull()) })
                            }
                            FeroviaTextField(eid, { eid = it }, "Employee ID", "profile_user_${idx}_employee_id_input")
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                OutlinedButton({ viewModel.saveEmployeeId(user.id, eid) }, Modifier.defaultMinSize(minHeight = 48.dp).testTag("profile_user_${idx}_employee_id_save_btn")) {
                                    Text("Save ID", color = TealPrimary)
                                }
                                if (session.isAdmin && user.id != session.userId) {
                                    val nextRole = if (user.role == "admin") "employee" else "admin"
                                    OutlinedButton(
                                        onClick = { viewModel.updateUserRole(user.id, nextRole) },
                                        modifier = Modifier.defaultMinSize(minWidth = 48.dp, minHeight = 48.dp).testTag("profile_user_${idx}_role_btn"),
                                    ) { Text(text = if (nextRole == "admin") "Make Admin" else "Make Employee", color = TealPrimary) }
                                }
                            }
                            // not for your own account; Admin accounts can only be handled by an Admin
                            if (user.id != session.userId && (session.isAdmin || user.role != "admin")) {
                                AccountActions(idx, user.email, user.isActive, { viewModel.setActive(user.id, it) }, { viewModel.resetPassword(user.id) })
                            }
                        }
                    }
                }
            }
        }
        if (uiState.addOpen) {
            AddEmployeeDialog(uiState.designations, uiState.addError, uiState.adding, viewModel::addEmployee, viewModel::closeAddEmployee)
        }
        uiState.temporary?.let { (email, password) -> TemporaryPasswordDialog(email, password, viewModel::dismissTemporaryPassword) }

        if (com.ferovia.app.ui.RolePolicy.canEditOrganisms(session.permissions)) {
            OutlinedButton({ onEditOrganisms() }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("profile_organisms_btn")) {
                Text("Edit organism presets", color = TealPrimary)
            }
        }
        Spacer(modifier = Modifier.height(16.dp))
    }
}
