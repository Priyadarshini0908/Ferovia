package com.ferovia.app.ui.screens.profile

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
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
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.ferovia.app.ui.components.FeroviaErrorBanner
import com.ferovia.app.ui.components.FeroviaPrimaryButton
import com.ferovia.app.ui.components.FeroviaRoleBadge
import com.ferovia.app.ui.components.FeroviaTextField
import com.ferovia.app.ui.theme.NavyBackground
import com.ferovia.app.ui.theme.NavySurface
import com.ferovia.app.ui.theme.StatusCritical
import com.ferovia.app.ui.theme.StatusSuccess
import com.ferovia.app.ui.theme.TealPrimary
import com.ferovia.app.ui.theme.TextSecondary

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ProfileScreen(
    onLoggedOut: () -> Unit,
    onSettings: () -> Unit = {},
    viewModel: ProfileViewModel = hiltViewModel(),
) {
    val session by viewModel.session.collectAsStateWithLifecycle()
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()

    var fullName by remember(session.fullName) { mutableStateOf(session.fullName) }
    var organization by remember(session.organization) { mutableStateOf(session.organization) }
    var bio by remember(session.bio) { mutableStateOf(session.bio) }
    val me = uiState.me
    var phone by remember(me?.phone) { mutableStateOf(me?.phone ?: "") }
    var department by remember(me?.department) { mutableStateOf(me?.department ?: "") }

    var editOpen by remember { mutableStateOf(false) }       // both forms are collapsed by default
    var passwordOpen by remember { mutableStateOf(false) }
    LaunchedEffect(uiState.statusMessage) { if (uiState.statusMessage == "Profile saved.") editOpen = false }
    var oldPassword by remember { mutableStateOf("") }
    var newPassword by remember { mutableStateOf("") }
    var confirmPassword by remember { mutableStateOf("") }

    LaunchedEffect(Unit) {
        viewModel.refreshProfile()
    }
    com.ferovia.app.ui.components.LivePoll { viewModel.refreshProfile() }   // profile edited on the web shows up here

    val scroll = rememberScrollState()
    // Feedback banners live at the top of the page: scroll there so a press on Save / Update never looks "dead".
    LaunchedEffect(uiState.error, uiState.statusMessage) {
        if (uiState.error != null || uiState.statusMessage != null) scroll.animateScrollTo(0)
    }
    // Only wipe the password fields after the change actually succeeded.
    LaunchedEffect(uiState.statusMessage) {
        if (uiState.statusMessage?.contains("assword", ignoreCase = true) == true) {
            oldPassword = ""; newPassword = ""; confirmPassword = ""
        }
    }

    Column(
        verticalArrangement = Arrangement.spacedBy(16.dp),
        modifier = Modifier
            .fillMaxSize()
            .background(NavyBackground)
            // The window is edge-to-edge, so Android no longer resizes it for the keyboard: without this the open keyboard covers the lower form
            // fields, a tap on one lands on a keyboard key, and the character is typed into the field that has focus.
            .imePadding()
            .verticalScroll(scroll)
            .padding(16.dp),
    ) {
        com.ferovia.app.ui.components.AppTopBar()
        if (uiState.refreshing) {
            androidx.compose.material3.LinearProgressIndicator(
                color = TealPrimary, modifier = Modifier.fillMaxWidth().testTag("profile_loading_indicator"),
            )
        }
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(Modifier.weight(1f)) {
                Text(
                    text = "Profile",
                    style = MaterialTheme.typography.headlineMedium,
                    modifier = Modifier.testTag("profile_title_text"),
                )
                Text(
                    text = session.email,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.testTag("profile_email_text"),
                )
            }
            FeroviaRoleBadge(role = session.title, tag = "profile_role_text")
            if (com.ferovia.app.ui.RolePolicy.hasSettings(session.permissions)) {
                IconButton(onSettings, Modifier.testTag("settings_gear_btn")) {
                    Icon(Icons.Filled.Settings, contentDescription = "Settings", tint = TealPrimary)
                }
            }
        }

        if (uiState.error != null) {
            FeroviaErrorBanner(message = uiState.error!!, tag = "profile_error_banner")
        }

        if (uiState.statusMessage != null) {
            Text(
                text = uiState.statusMessage!!,
                color = StatusSuccess,
                style = MaterialTheme.typography.bodyLarge,
                modifier = Modifier.testTag("profile_status_text"),
            )
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = NavySurface),
            shape = RoundedCornerShape(16.dp),
            modifier = Modifier.fillMaxWidth().testTag("profile_summary_card"),
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(16.dp)) {
                // the role is shown once, in the header above (profile_role_text); the card only repeats nothing
                Text(session.fullName.ifBlank { session.email }, style = MaterialTheme.typography.titleMedium, modifier = Modifier.testTag("profile_name_text"))
                Text("Employee ID (set by an Admin): ${me?.employeeId?.ifBlank { "–" } ?: "–"}", color = TextSecondary, modifier = Modifier.testTag("profile_employee_id_text"))
                Text("Joined: ${shortDate(me?.dateJoined, "–")}", color = TextSecondary, modifier = Modifier.testTag("profile_joined_text"))
                Text("Last login: ${shortDate(me?.lastLogin, "Never")}", color = TextSecondary, modifier = Modifier.testTag("profile_last_login_text"))
                Text("Phone: ${me?.phone?.ifBlank { "–" } ?: "–"}", color = TextSecondary, modifier = Modifier.testTag("profile_phone_text"))
                Text("Designation (set by an Admin): ${me?.designation?.ifBlank { "–" } ?: "–"}", color = TextSecondary, modifier = Modifier.testTag("profile_designation_text"))
                Text("Department: ${me?.department?.ifBlank { "–" } ?: "–"}", color = TextSecondary, modifier = Modifier.testTag("profile_department_text"))
                Text("Batches created: ${me?.batchesCreated ?: 0}", color = TextSecondary, modifier = Modifier.testTag("profile_batches_created_text"))
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = NavySurface),
            shape = RoundedCornerShape(16.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(16.dp)) {
                Text("Permissions", style = MaterialTheme.typography.titleMedium, modifier = Modifier.testTag("profile_permissions_title_text"))
                // the permission chip grid (replaces the plain "What you can do" bullet list); the last backend entry is the self-edit note, not a permission
                FlowRow(
                    modifier = Modifier.fillMaxWidth().testTag("profile_permissions_grid"),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    (me?.capabilities ?: emptyList()).filterNot { it.startsWith("Edit your own") }.forEachIndexed { i, c ->
                        Surface(shape = RoundedCornerShape(50), color = StatusSuccess.copy(alpha = 0.12f), border = BorderStroke(1.dp, StatusSuccess)) {
                            Text(c, color = StatusSuccess, style = MaterialTheme.typography.labelMedium,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp).testTag("profile_permission_chip_${i}_text"))
                        }
                    }
                }
            }
        }

        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton({ editOpen = !editOpen }, Modifier.weight(1f).defaultMinSize(minHeight = 48.dp).testTag("profile_edit_toggle_btn")) { Text("Edit profile", color = TealPrimary) }
            OutlinedButton({ passwordOpen = !passwordOpen }, Modifier.weight(1f).defaultMinSize(minHeight = 48.dp).testTag("profile_password_toggle_btn")) { Text("Change password", color = TealPrimary) }
        }

        if (editOpen) Card(
            colors = CardDefaults.cardColors(containerColor = NavySurface),
            shape = RoundedCornerShape(16.dp),
            modifier = Modifier.fillMaxWidth().testTag("profile_edit_form"),
        ) {
            Column(
                verticalArrangement = Arrangement.spacedBy(12.dp),
                modifier = Modifier.padding(16.dp),
            ) {
                Text(text = "Account Details", style = MaterialTheme.typography.titleMedium)
                FeroviaTextField(
                    value = fullName,
                    onValueChange = { fullName = it; viewModel.clearMessages() },
                    label = "Full Name",
                    tag = "profile_fullname_input",
                )
                FeroviaTextField(phone, { phone = it }, "Phone", "profile_phone_input", keyboardType = KeyboardType.Phone)
                FeroviaTextField(me?.designation ?: "", {}, "Designation (set by an Admin)", "profile_designation_input", enabled = false)
                FeroviaTextField(department, { department = it }, "Department", "profile_department_input")
                FeroviaTextField(
                    value = organization,
                    onValueChange = { organization = it },
                    label = "Organization",
                    tag = "profile_org_input",
                )
                FeroviaTextField(
                    value = bio,
                    onValueChange = { bio = it },
                    label = "Bio",
                    tag = "profile_bio_input",
                    singleLine = false,
                )
                FeroviaPrimaryButton(
                    text = "Save Profile",
                    tag = "profile_save_btn",
                    loading = uiState.isLoading,
                    onClick = { viewModel.updateProfile(fullName, organization, bio, phone, "", department) },
                )
            }
        }

        if (passwordOpen) Card(
            colors = CardDefaults.cardColors(containerColor = NavySurface),
            shape = RoundedCornerShape(16.dp),
            modifier = Modifier.fillMaxWidth().testTag("profile_password_form"),
        ) {
            Column(
                verticalArrangement = Arrangement.spacedBy(12.dp),
                modifier = Modifier.padding(16.dp),
            ) {
                Text(text = "Change Password", style = MaterialTheme.typography.titleMedium)
                FeroviaTextField(
                    value = oldPassword,
                    onValueChange = { oldPassword = it },
                    label = "Current Password",
                    tag = "profile_old_password_input",
                    isPassword = true,
                    keyboardType = KeyboardType.Password,
                )
                FeroviaTextField(
                    value = newPassword,
                    onValueChange = { newPassword = it },
                    label = "New Password",
                    tag = "profile_new_password_input",
                    isPassword = true,
                    keyboardType = KeyboardType.Password,
                )
                FeroviaTextField(
                    value = confirmPassword,
                    onValueChange = { confirmPassword = it },
                    label = "Confirm New Password",
                    tag = "profile_confirm_password_input",
                    isPassword = true,
                    keyboardType = KeyboardType.Password,
                )
                FeroviaPrimaryButton(
                    text = "Update Password",
                    tag = "profile_change_password_btn",
                    loading = uiState.isLoading,
                    onClick = {
                        viewModel.changePassword(oldPassword, newPassword, confirmPassword)
                    },
                )
            }
        }

        OutlinedButton(
            onClick = { viewModel.logout(onLoggedOut) },
            colors = ButtonDefaults.outlinedButtonColors(contentColor = StatusCritical),
            modifier = Modifier
                .fillMaxWidth()
                .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
                .testTag("profile_logout_btn"),
        ) {
            Text("Sign Out")
        }

        Spacer(modifier = Modifier.height(16.dp))
    }
}

/** "2026-12-12T09:15:00Z" -> "2026-12-12 09:15"; blank -> fallback. */
fun shortDate(v: String?, fallback: String): String = if (v.isNullOrBlank()) fallback else v.replace('T', ' ').take(16)
