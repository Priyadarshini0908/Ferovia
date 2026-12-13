package com.ferovia.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.getValue
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.ferovia.app.data.local.TokenDataStore
import com.ferovia.app.data.local.UserSession
import com.ferovia.app.ui.navigation.FeroviaNavHost
import com.ferovia.app.ui.theme.FeroviaTheme
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject

@AndroidEntryPoint
class MainActivity : ComponentActivity() {

    @Inject
    lateinit var tokenDataStore: TokenDataStore

    @OptIn(ExperimentalComposeUiApi::class)
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            // null = not read yet. Starting from "signed out" made a rotation rebuild navigation on the Dashboard.
            val session: UserSession? by tokenDataStore.sessionFlow.collectAsStateWithLifecycle(
                initialValue = null
            )
            FeroviaTheme {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .semantics { testTagsAsResourceId = true }
                ) {
                    session?.let { FeroviaNavHost(isLoggedIn = it.isLoggedIn) }
                }
            }
        }
    }
}
