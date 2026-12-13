package com.ferovia.app.ui.screens.profile

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import com.ferovia.app.data.remote.dto.DesignationDto
import com.ferovia.app.ui.components.FeroviaDropdown
import com.ferovia.app.ui.components.FeroviaErrorBanner
import com.ferovia.app.ui.components.FeroviaTextField
import com.ferovia.app.ui.theme.StatusCritical
import com.ferovia.app.ui.theme.TealPrimary
import com.ferovia.app.ui.theme.TextMuted

/** Dialogs are separate windows, so each one turns test tags into resource ids again for Appium. */
@OptIn(androidx.compose.ui.ExperimentalComposeUiApi::class)
private fun Modifier.dialogTag(tag: String) = semantics { testTagsAsResourceId = true }.testTag(tag)

@Composable
internal fun AddEmployeeDialog(
    designations: List<DesignationDto>,
    error: String?,
    busy: Boolean,
    onCreate: (String, String, String, String, Int?) -> Unit,
    onDismiss: () -> Unit,
) {
    var name by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var phone by remember { mutableStateOf("") }
    var employeeId by remember { mutableStateOf("") }
    var designation by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        modifier = Modifier.dialogTag("employee_dialog"),
        title = { Text("Add employee") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                error?.let { FeroviaErrorBanner(it, "employee_error_banner") }
                FeroviaTextField(name, { name = it }, "Full name", "employee_name_input")
                FeroviaTextField(email, { email = it }, "Email", "employee_email_input")
                FeroviaTextField(phone, { phone = it }, "Phone", "employee_phone_input")
                FeroviaTextField(employeeId, { employeeId = it }, "Employee ID", "employee_id_input")
                FeroviaDropdown("Designation", designation, listOf("" to "No designation (view only)") + designations.map { it.id.toString() to it.name },
                    "employee_designation_dropdown", { designation = it })
                Text("Permissions come from the designation.", color = TextMuted)
            }
        },
        confirmButton = {
            TextButton({ onCreate(name, email, phone, employeeId, designation.toIntOrNull()) }, Modifier.testTag("employee_create_btn"), enabled = !busy) {
                Text(if (busy) "Creating…" else "Create account", color = TealPrimary)
            }
        },
        dismissButton = { TextButton(onDismiss, Modifier.testTag("employee_cancel_btn")) { Text("Cancel") } },
    )
}

/** The only moment a temporary password is visible. It can only be closed with Done, so it is not lost by a stray tap. */
@Composable
internal fun TemporaryPasswordDialog(email: String, password: String, onDone: () -> Unit) {
    val clipboard = LocalClipboardManager.current
    var copied by remember(password) { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = {},
        modifier = Modifier.dialogTag("temp_password_dialog"),
        title = { Text("Temporary password") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(email, color = TextMuted)
                SelectionContainer {
                    Text(password, style = MaterialTheme.typography.titleLarge, fontFamily = FontFamily.Monospace, modifier = Modifier.testTag("temp_password_text"))
                }
                Text(if (copied) "Copied." else "Shown only once. Give it to the employee; they must change it at first sign-in.",
                    color = TextMuted, modifier = Modifier.testTag("temp_password_note_text"))
                OutlinedButton({ clipboard.setText(AnnotatedString(password)); copied = true }, Modifier.defaultMinSize(minHeight = 48.dp).testTag("temp_password_copy_btn")) {
                    Text("Copy", color = TealPrimary)
                }
            }
        },
        confirmButton = { TextButton(onDone, Modifier.testTag("temp_password_close_btn")) { Text("Done", color = TealPrimary) } },
    )
}

/** Deactivate / reactivate and reset password for one user, each confirmed before it signs the person out. */
@Composable
internal fun AccountActions(index: Int, email: String, active: Boolean, onActive: (Boolean) -> Unit, onReset: () -> Unit) {
    var confirm by remember { mutableStateOf<Pair<String, () -> Unit>?>(null) }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton({
            if (active) confirm = "Deactivate $email? They are signed out and cannot log in." to { onActive(false) } else onActive(true)
        }, Modifier.defaultMinSize(minHeight = 48.dp).testTag("profile_user_${index}_active_btn")) {
            Text(if (active) "Deactivate" else "Reactivate", color = if (active) StatusCritical else TealPrimary)
        }
        OutlinedButton({ confirm = "Reset the password of $email? They are signed out everywhere." to onReset },
            Modifier.defaultMinSize(minHeight = 48.dp).testTag("profile_user_${index}_reset_password_btn")) {
            Text("Reset password", color = TealPrimary)
        }
    }
    confirm?.let { (text, action) ->
        AlertDialog(
            onDismissRequest = { confirm = null },
            modifier = Modifier.dialogTag("user_confirm_dialog"),
            text = { Text(text) },
            confirmButton = { TextButton({ confirm = null; action() }, Modifier.testTag("user_confirm_btn")) { Text("Confirm", color = StatusCritical) } },
            dismissButton = { TextButton({ confirm = null }, Modifier.testTag("user_cancel_btn")) { Text("Cancel") } },
        )
    }
}
