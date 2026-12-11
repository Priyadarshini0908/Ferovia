package com.ferovia.app.ui.screens.auth

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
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
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import com.ferovia.app.ui.components.Illustration
import com.ferovia.app.ui.components.FeroviaErrorBanner
import com.ferovia.app.ui.components.FeroviaPrimaryButton
import com.ferovia.app.ui.components.FeroviaTextField
import com.ferovia.app.ui.theme.NavyBackground
import com.ferovia.app.ui.theme.NavySurface
import com.ferovia.app.ui.theme.TealPrimary
import com.ferovia.app.ui.theme.TextSecondary

@Composable
fun LoginScreen(
    onNavigateRegister: () -> Unit,
    onAuthenticated: () -> Unit,
    viewModel: AuthViewModel = hiltViewModel(),
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }

    LaunchedEffect(uiState.authenticated) {
        if (uiState.authenticated) {
            onAuthenticated()
        }
    }

    Column(
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = Modifier
            .fillMaxSize()
            .background(NavyBackground)
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
    ) {
        Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxWidth()) {
            Illustration(com.ferovia.app.R.drawable.ill_login_header, Modifier.fillMaxWidth().height(130.dp))
            Illustration(com.ferovia.app.R.drawable.ic_logo, Modifier.height(110.dp))
        }
        Text(
            text = "Ferovia",
            style = MaterialTheme.typography.headlineMedium,
            color = TealPrimary,
            modifier = Modifier.testTag("login_title_text"),
        )
        Text(
            text = "FermentIQ Bioprocess Monitor",
            style = MaterialTheme.typography.bodyMedium,
            color = TextSecondary,
            modifier = Modifier.testTag("login_subtitle_text"),
        )
        Spacer(modifier = Modifier.height(24.dp))

        Card(
            colors = CardDefaults.cardColors(containerColor = NavySurface),
            shape = RoundedCornerShape(16.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(
                verticalArrangement = Arrangement.spacedBy(14.dp),
                modifier = Modifier.padding(20.dp),
            ) {
                Text(
                    text = "Sign In",
                    style = MaterialTheme.typography.titleLarge,
                )

                if (uiState.error != null) {
                    FeroviaErrorBanner(
                        message = uiState.error!!,
                        tag = "login_error_banner",
                    )
                }

                FeroviaTextField(
                    value = email,
                    onValueChange = {
                        email = it
                        viewModel.clearError()
                    },
                    label = "Email",
                    tag = "login_email_input",
                    keyboardType = KeyboardType.Email,
                )

                FeroviaTextField(
                    value = password,
                    onValueChange = {
                        password = it
                        viewModel.clearError()
                    },
                    label = "Password",
                    tag = "login_password_input",
                    isPassword = true,
                    keyboardType = KeyboardType.Password,
                )

                FeroviaPrimaryButton(
                    text = "Sign In",
                    tag = "login_submit_btn",
                    loading = uiState.isLoading,
                    onClick = { viewModel.login(email, password) },
                )

                TextButton(
                    onClick = onNavigateRegister,
                    modifier = Modifier
                        .align(Alignment.CenterHorizontally)
                        .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
                        .testTag("login_register_btn"),
                ) {
                    Text(
                        text = "Need an account? Register",
                        color = TealPrimary,
                    )
                }
            }
        }
    }
}
