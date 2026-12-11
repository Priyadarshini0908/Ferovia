package com.ferovia.app.ui.screens.dashboard

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ferovia.app.data.remote.dto.DashboardSummaryDto
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.FeroviaRepository
import com.ferovia.app.ui.components.*
import com.ferovia.app.ui.theme.*
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class DashboardUiState(
    val loading: Boolean = true,
    val error: String? = null,
    val data: DashboardSummaryDto? = null,
)

@HiltViewModel
class DashboardViewModel @Inject constructor(private val repo: FeroviaRepository) : ViewModel() {
    private val _state = MutableStateFlow(DashboardUiState())
    val state: StateFlow<DashboardUiState> = _state.asStateFlow()


    fun load() = viewModelScope.launch {
        _state.update { it.copy(loading = true, error = null) }
        when (val r = repo.dashboard()) {
            is ApiResult.Success -> _state.update { DashboardUiState(false, null, r.data) }
            is ApiResult.Error -> _state.update { it.copy(loading = false, error = r.message) }
        }
    }.let { }
}

@Composable
fun DashboardScreen(vm: DashboardViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    ReloadOnResume { vm.load() }
    Column(
        Modifier.fillMaxSize().background(NavyBackground).verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text("Dashboard", color = TealPrimary, style = androidx.compose.material3.MaterialTheme.typography.headlineMedium,
            modifier = Modifier.testTag("dashboard_title_text"))
        LoadState(s.loading, s.error, "dashboard", vm::load)
        val d = s.data ?: return@Column
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            KpiCard("Total batches", d.totalBatches.toString(), "dashboard_total_card", Modifier.weight(1f), TealPrimary)
            KpiCard("Active", d.activeBatches.toString(), "dashboard_active_card", Modifier.weight(1f), VioletAccent)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            KpiCard("Completed", d.completedBatches.toString(), "dashboard_completed_card", Modifier.weight(1f), SkySecondary)
            KpiCard("Avg yield", "%.1f".format(d.avgProductYield), "dashboard_yield_card", Modifier.weight(1f), AmberAccent)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            KpiCard("Avg temp °C", "%.1f".format(d.avgTemperature), "dashboard_temp_card", Modifier.weight(1f), CoralAccent)
            KpiCard("Avg pH", "%.2f".format(d.avgPh), "dashboard_ph_card", Modifier.weight(1f), VioletAccent)
        }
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
