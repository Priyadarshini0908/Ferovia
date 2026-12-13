package com.ferovia.app.ui.screens.alerts

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ferovia.app.data.local.TokenDataStore
import com.ferovia.app.data.local.UserSession
import com.ferovia.app.data.remote.dto.AlertDto
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.FeroviaRepository
import com.ferovia.app.ui.components.*
import com.ferovia.app.ui.theme.*
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import javax.inject.Inject

data class AlertsState(
    val loading: Boolean = true, val error: String? = null,
    val items: List<AlertDto> = emptyList(), val severity: String = "",
)

@HiltViewModel
class AlertsViewModel @Inject constructor(
    private val repo: FeroviaRepository,
    tokens: TokenDataStore,
) : ViewModel() {
    val session: StateFlow<UserSession> = tokens.sessionFlow.stateIn(viewModelScope, SharingStarted.Eagerly, UserSession())
    private val _s = MutableStateFlow(AlertsState())
    val state: StateFlow<AlertsState> = _s.asStateFlow()

    fun load() { viewModelScope.launch {
        _s.update { it.copy(loading = true, error = null) }
        when (val r = repo.alerts(_s.value.severity)) {
            is ApiResult.Success -> _s.update { it.copy(loading = false, items = r.data.results) }
            is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message, items = emptyList()) }
        }
        repo.refreshUnread()
    } }

    fun setSeverity(v: String) { _s.update { it.copy(severity = v) }; load() }

    fun markRead(id: Int) { viewModelScope.launch {
        when (val r = repo.markRead(id)) {
            is ApiResult.Success -> _s.update { st -> st.copy(items = st.items.map { if (it.id == id) it.copy(isRead = true) else it }) }
            is ApiResult.Error -> _s.update { it.copy(error = r.message) }
        }
    } }
}

private val SEVERITY_OPTIONS = listOf("" to "All", "critical" to "Critical", "warning" to "Warning", "info" to "Info")

@Composable
fun AlertsScreen(vm: AlertsViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    val session by vm.session.collectAsStateWithLifecycle()
    ReloadOnResume { vm.load() }
    LivePoll { vm.load() }
    Column(Modifier.fillMaxSize().background(NavyBackground).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        AppTopBar()
        SectionBanner(com.ferovia.app.R.drawable.ill_alerts, "alerts_banner_image", height = 64.dp)
        Text("Alerts", color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("alerts_title_text"))
        FeroviaDropdown("Severity", s.severity, SEVERITY_OPTIONS, "alerts_severity_dropdown", vm::setSeverity)
        LoadState(s.loading, s.error, "alerts") { vm.load() }
        if (!s.loading && s.error == null && s.items.isEmpty()) {
            EmptyState("No alerts.", "alerts_empty_text")
        }
        androidx.compose.material3.pulltorefresh.PullToRefreshBox(isRefreshing = s.loading, onRefresh = { vm.load() }, modifier = Modifier.weight(1f)) {
        LazyColumn(Modifier.fillMaxSize().testTag("alerts_list"), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            itemsIndexed(s.items, key = { _, a -> a.id }) { i, a ->
                Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(NavySurface).padding(12.dp).testTag("alerts_item_${i}_card")) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        SeverityChip(a.severity, "alerts_item_${i}_severity_text")
                        Text(if (a.isRead) "Read" else "Unread", color = if (a.isRead) TextMuted else StatusWarning,
                            modifier = Modifier.testTag("alerts_item_${i}_state_text"))
                    }
                    Text(a.title, color = TextPrimary, modifier = Modifier.testTag("alerts_item_${i}_title_text"))
                    Text(a.recommendation, color = TextMuted, style = MaterialTheme.typography.bodySmall)
                    if (!a.isRead && session.can("alert.acknowledge")) {
                        OutlinedButton({ vm.markRead(a.id) }, Modifier.defaultMinSize(minHeight = 48.dp).testTag("alerts_item_${i}_mark_read_btn")) {
                            Text("Mark read", color = TealPrimary)
                        }
                    }
                }
            }
        }
        }
    }
}
