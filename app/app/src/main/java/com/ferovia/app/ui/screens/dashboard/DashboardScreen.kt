package com.ferovia.app.ui.screens.dashboard

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ferovia.app.data.remote.dto.*
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.FeroviaRepository
import com.ferovia.app.ui.components.*
import com.ferovia.app.ui.theme.*
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class DashboardUiState(
    val loading: Boolean = true,
    val error: String? = null,
    val data: DashboardSummaryDto? = null,
    val analytics: AnalyticsDto? = null,
    val analyticsLoading: Boolean = false,
    val analyticsError: String? = null,
    val organism: String = "",
    val variable: String = "product_g_l",
    val glossaryOpen: Boolean = false,
    val glossary: GlossaryDto? = null,
    val glossaryLoading: Boolean = false,
    val glossaryError: String? = null,
    val myBatches: List<BatchDto> = emptyList(),
)

@HiltViewModel
class DashboardViewModel @Inject constructor(
    private val repo: FeroviaRepository,
    tokens: com.ferovia.app.data.local.TokenDataStore,
) : ViewModel() {
    val session: StateFlow<com.ferovia.app.data.local.UserSession> = tokens.sessionFlow.stateIn(
        viewModelScope, kotlinx.coroutines.flow.SharingStarted.Eagerly, com.ferovia.app.data.local.UserSession(),
    )
    private val _state = MutableStateFlow(DashboardUiState())
    val state: StateFlow<DashboardUiState> = _state.asStateFlow()


    fun load() = viewModelScope.launch {
        _state.update { it.copy(loading = true, error = null) }
        when (val r = repo.dashboard()) {
            is ApiResult.Success -> _state.update { it.copy(loading = false, error = null, data = r.data) }
            is ApiResult.Error -> _state.update { it.copy(loading = false, error = r.message) }
        }
        if (session.value.role == "operator") (repo.myBatches() as? ApiResult.Success)?.let { r -> _state.update { it.copy(myBatches = r.data.results) } }
        loadAnalytics()
    }.let { }

    private suspend fun loadAnalytics() {
        _state.update { it.copy(analyticsLoading = true, analyticsError = null) }
        when (val r = repo.analytics(_state.value.variable)) {
            is ApiResult.Success -> _state.update {
                val keep = it.organism.takeIf { o -> r.data.organisms.any { x -> x.organism == o } }
                it.copy(analyticsLoading = false, analytics = r.data, organism = keep ?: r.data.organisms.firstOrNull()?.organism.orEmpty())
            }
            is ApiResult.Error -> _state.update { it.copy(analyticsLoading = false, analyticsError = r.message) }
        }
    }

    fun selectOrganism(o: String) = _state.update { it.copy(organism = o) }

    fun selectVariable(v: String) {
        _state.update { it.copy(variable = v) }
        viewModelScope.launch { loadAnalytics() }
    }

    fun openGlossary() {
        _state.update { it.copy(glossaryOpen = true, glossaryError = null, glossaryLoading = it.glossary == null) }
        viewModelScope.launch {
            when (val r = repo.glossary()) {
                is ApiResult.Success -> _state.update { it.copy(glossary = r.data, glossaryLoading = false) }
                is ApiResult.Error -> _state.update { it.copy(glossaryLoading = false, glossaryError = r.message) }
            }
        }
    }

    fun closeGlossary() = _state.update { it.copy(glossaryOpen = false) }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DashboardScreen(vm: DashboardViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    ReloadOnResume { vm.load() }
    LivePoll { vm.load() }
    if (s.glossaryOpen) GlossaryDialog(s.glossary, s.glossaryLoading, s.glossaryError, vm::closeGlossary)
    PullToRefreshBox(isRefreshing = s.loading, onRefresh = { vm.load() }, modifier = Modifier.fillMaxSize().background(NavyBackground)) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        AppTopBar()
        SectionBanner(com.ferovia.app.R.drawable.ill_dashboard, "dashboard_banner_image")
        val me by vm.session.collectAsStateWithLifecycle()
        Row(Modifier.fillMaxWidth().testTag("dashboard_signed_in_row"), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
            Text("Signed in as ${me.fullName.ifBlank { me.email }} · ${com.ferovia.app.ui.RolePolicy.label(me.role)}", color = TextSecondary,
                modifier = Modifier.weight(1f).testTag("dashboard_signed_in_text"))
            FeroviaRoleBadge(me.role, "dashboard_role_badge")
        }
        if (com.ferovia.app.ui.RolePolicy.showsMyBatches(me.role)) {
            SectionTitle("My batches", "dashboard_my_batches_title_text")
            if (s.myBatches.isEmpty()) LegendText("You have not created any batches yet.", tag = "dashboard_my_batches_empty_text")
            Column(Modifier.testTag("dashboard_my_batches_list"), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                s.myBatches.forEachIndexed { i, b ->
                    Row(Modifier.fillMaxWidth().background(NavySurface, androidx.compose.foundation.shape.RoundedCornerShape(12.dp)).padding(12.dp).testTag("dashboard_my_batch_${i}_card"),
                        horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                        Text("${b.batchCode} – ${b.name}", color = TextPrimary, modifier = Modifier.weight(1f))
                        StatusChip(b.status, "dashboard_my_batch_${i}_status_chip")
                    }
                }
            }
        }
        Text("Dashboard", color = TealPrimary, style = androidx.compose.material3.MaterialTheme.typography.headlineMedium,
            modifier = Modifier.testTag("dashboard_title_text"))
        LoadState(s.loading, s.error, "dashboard", vm::load)
        PhotoCard(com.ferovia.app.R.drawable.photo_tanks, "Live fermentation overview", "dashboard_photo_image", height = 110.dp)
        val d = s.data ?: return@Column
        val org = s.analytics?.organisms?.firstOrNull { it.organism == s.organism }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            KpiCard("Total batches", d.totalBatches.toString(), "dashboard_total_card", Modifier.weight(1f), TealPrimary, Icons.Filled.Biotech)
            KpiCard("Active", d.activeBatches.toString(), "dashboard_active_card", Modifier.weight(1f), VioletAccent, Icons.Filled.PlayCircle)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            KpiCard("Completed", d.completedBatches.toString(), "dashboard_completed_card", Modifier.weight(1f), SkySecondary, Icons.Filled.CheckCircle)
            KpiCard("Titre g/L (${org?.organism?.substringBefore(" ")?.take(12) ?: "organism"})", fmt(org?.mean("titre"), 1), "dashboard_yield_card", Modifier.weight(1f), AmberAccent, Icons.Filled.TrendingUp)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            KpiCard("Mean |ΔT| °C", fmt(org?.mean("mean_abs_dev_temperature"), 2), "dashboard_temp_card", Modifier.weight(1f), CoralAccent, Icons.Filled.Thermostat)
            KpiCard("Mean |ΔpH|", fmt(org?.mean("mean_abs_dev_ph"), 2), "dashboard_ph_card", Modifier.weight(1f), VioletAccent, Icons.Filled.WaterDrop)
        }
        AnalyticsSection(
            s.analytics, s.organism, s.variable, s.analyticsLoading, s.analyticsError,
            onOrganism = vm::selectOrganism, onVariable = vm::selectVariable, onGlossary = vm::openGlossary, onRetry = vm::load,
        )
        SectionTitle("Batch status", "dashboard_status_title_text")
        FeroviaBarChart(
            labels = d.statusBreakdown.keys.toList(),
            values = d.statusBreakdown.values.map { it.toDouble() },
            colors = d.statusBreakdown.keys.map { statusColor(it) },
            tag = "dashboard_status_chart",
        )
        LegendText(d.statusBreakdown.entries.joinToString("  ") { "${it.key}: ${it.value}" }, tag = "dashboard_status_legend_text")
        SectionTitle("Temperature (current vs target)", "dashboard_temp_title_text")
        FeroviaLineChart(listOf(d.temperatureTrend.map { it.current }, d.temperatureTrend.map { it.target }), "dashboard_temp_chart")
        SectionTitle("pH (current vs target)", "dashboard_ph_title_text")
        FeroviaLineChart(listOf(d.phTrend.map { it.current }, d.phTrend.map { it.target }), "dashboard_ph_chart")
        SectionTitle("Yield & biomass trend", "dashboard_yield_title_text")
        FeroviaLineChart(listOf(d.yieldTrend.map { it.productYield }, d.yieldTrend.map { it.biomass }), "dashboard_yield_chart")
    }
    }
}
