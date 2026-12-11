package com.ferovia.app.ui.screens.twin

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ferovia.app.data.remote.dto.SimulateRequest
import com.ferovia.app.data.remote.dto.SimulationResponse
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.FeroviaRepository
import com.ferovia.app.ui.components.*
import com.ferovia.app.ui.theme.*
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import javax.inject.Inject

data class TwinState(val loading: Boolean = false, val error: String? = null, val result: SimulationResponse? = null)

data class TwinField(val key: String, val label: String, val default: String, val min: Double, val max: Double)

val TWIN_FIELDS = listOf(
    TwinField("mu_max", "μmax (1/h)", "0.45", 0.001, 5.0),
    TwinField("ks", "Ks (g/L)", "2.5", 0.001, 200.0),
    TwinField("y_xs", "Yxs", "0.5", 0.01, 5.0),
    TwinField("y_px", "Ypx", "0.35", 0.0, 5.0),
    TwinField("x0", "X0 biomass (g/L)", "1", 0.001, 200.0),
    TwinField("s0", "S0 substrate (g/L)", "25", 0.0, 500.0),
    TwinField("p0", "P0 product (g/L)", "0", 0.0, 500.0),
    TwinField("duration", "Duration (h)", "24", 0.5, 240.0),
    TwinField("dt", "Step dt (h)", "0.5", 0.05, 4.0),
)

/** Returns a parsed request or an error message. */
fun parseTwinInputs(values: Map<String, String>): Pair<SimulateRequest?, String?> {
    val d = mutableMapOf<String, Double>()
    for (f in TWIN_FIELDS) {
        val v = values[f.key]?.trim()?.toDoubleOrNull() ?: return null to "${f.label} must be a number."
        if (v < f.min || v > f.max) return null to "${f.label} must be between ${f.min} and ${f.max}."
        d[f.key] = v
    }
    return SimulateRequest(d["mu_max"]!!, d["ks"]!!, d["y_xs"]!!, d["y_px"]!!, d["x0"]!!, d["s0"]!!, d["p0"]!!, d["duration"]!!, d["dt"]!!) to null
}

@HiltViewModel
class TwinViewModel @Inject constructor(private val repo: FeroviaRepository) : ViewModel() {
    private val _s = MutableStateFlow(TwinState())
    val state: StateFlow<TwinState> = _s.asStateFlow()
    fun simulate(values: Map<String, String>) {
        val (req, err) = parseTwinInputs(values)
        if (req == null) { _s.update { it.copy(error = err) }; return }
        viewModelScope.launch {
            _s.update { it.copy(loading = true, error = null) }
            when (val r = repo.simulate(req)) {
                is ApiResult.Success -> _s.value = TwinState(false, null, r.data)
                is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message) }
            }
        }
    }
}

@Composable
fun TwinScreen(vm: TwinViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    val values = remember { mutableStateMapOf<String, String>().apply { TWIN_FIELDS.forEach { put(it.key, it.default) } } }
    Column(Modifier.fillMaxSize().background(NavyBackground).verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        AppTopBar()
        Text("Digital Twin", color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("twin_title_text"))
        Text("Monod kinetics, RK4 solver", color = TextMuted, modifier = Modifier.testTag("twin_subtitle_text"))
        Illustration(com.ferovia.app.R.drawable.ill_twin, Modifier.fillMaxWidth().height(110.dp))
        PhotoCard(com.ferovia.app.R.drawable.photo_microscope, "Growth kinetics: from cells to curves", "twin_photo_image", height = 100.dp)
        TWIN_FIELDS.forEach { f ->
            FeroviaTextField(values[f.key] ?: "", { values[f.key] = it }, f.label, "twin_${f.key}_input", keyboardType = KeyboardType.Decimal)
        }
        FeroviaPrimaryButton("Run simulation", "twin_run_btn", { vm.simulate(values) }, loading = s.loading)
        s.error?.let { FeroviaErrorBanner(it, "twin_error_banner") }
        s.result?.let { r ->
            KpiCard("Final biomass X", "%.3f".format(r.summary.finalX), "twin_final_x_card", accent = TealPrimary)
            KpiCard("Final substrate S", "%.3f".format(r.summary.finalS), "twin_final_s_card", accent = AmberAccent)
            KpiCard("Final product P", "%.3f".format(r.summary.finalP), "twin_final_p_card", accent = VioletAccent)
            KpiCard("Peak growth rate μ", "%.4f".format(r.summary.peakGrowthRate), "twin_peak_mu_card", accent = CoralAccent)
            SectionTitle("X (biomass), S (substrate), P (product) vs time", "twin_chart_title_text")
            FeroviaLineChart(listOf(r.biomass, r.substrate, r.product), "twin_chart")
            LegendText("Series order: X, S, P over ${r.summary.points} points", tag = "twin_legend_text")
        }
    }
}
