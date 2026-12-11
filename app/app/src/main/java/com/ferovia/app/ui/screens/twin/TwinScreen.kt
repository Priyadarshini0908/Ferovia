package com.ferovia.app.ui.screens.twin

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import com.ferovia.app.data.remote.dto.BatchDto
import com.ferovia.app.data.remote.dto.SimulateRequest
import com.ferovia.app.data.remote.dto.TwinPresetDto
import com.ferovia.app.data.remote.dto.TwinV2Dto
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.FeroviaRepository
import com.ferovia.app.ui.components.*
import com.ferovia.app.ui.theme.*
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import javax.inject.Inject

data class TwinState(
    val loading: Boolean = false,
    val error: String? = null,
    val result: TwinV2Dto? = null,
    val presets: List<TwinPresetDto> = emptyList(),
    val presetsError: String? = null,
    val batches: List<BatchDto> = emptyList(),
)

data class TwinField(val key: String, val label: String, val default: String, val min: Double, val max: Double)

val TWIN_FIELDS = listOf(
    TwinField("mu_max", "μmax / μopt (1/h)", "0.45", 0.001, 5.0),
    TwinField("ks", "Ks (g/L)", "2.5", 0.001, 200.0),
    TwinField("y_xs", "Yxs", "0.5", 0.01, 5.0),
    TwinField("y_px", "Ypx / α growth-linked product (g P/g X)", "0.35", 0.0, 50.0),
    TwinField("x0", "X0 biomass (g/L)", "1", 0.001, 200.0),
    TwinField("s0", "S0 substrate (g/L)", "25", 0.0, 500.0),
    TwinField("p0", "P0 product (g/L)", "0", 0.0, 500.0),
    TwinField("duration", "Duration (h)", "24", 0.5, 500.0),
    TwinField("dt", "Step dt (h)", "0.5", 0.05, 4.0),
)

/** Advanced (v2) parameters. Blank is allowed where `optional` (blank = null/none). Defaults equal the backend's neutral model. */
data class AdvField(val key: String, val label: String, val default: String, val min: Double, val max: Double, val optional: Boolean = false)

val ADV_FIELDS = listOf(
    AdvField("ki", "Ki substrate inhibition (g/L, blank = none)", "", 0.01, 100000.0, true),
    AdvField("k_o", "K_O oxygen half-sat. (% air sat., 0 = off)", "0", 0.0, 100.0),
    AdvField("t_min", "Tmin (°C)", "5", -10.0, 100.0),
    AdvField("t_opt", "Topt (°C)", "30", -10.0, 100.0),
    AdvField("t_max", "Tmax (°C)", "45", -10.0, 120.0),
    AdvField("ph_min", "pHmin", "3", 0.0, 14.0),
    AdvField("ph_opt", "pHopt", "5.5", 0.0, 14.0),
    AdvField("ph_max", "pHmax", "8", 0.0, 14.0),
    AdvField("lag_h", "Baranyi lag λ (h, 0 = none)", "0", 0.0, 200.0),
    AdvField("kd", "Death kd (1/h)", "0", 0.0, 5.0),
    AdvField("ms", "Maintenance ms (g S/g X/h)", "0", 0.0, 5.0),
    AdvField("beta", "β non-growth product (g P/g X/h)", "0", 0.0, 5.0),
    AdvField("kr", "Kr catabolite repression (g/L, blank = none)", "", 0.0001, 1000.0, true),
    AdvField("v0", "V0 volume (L)", "10", 0.1, 500000.0),
    AdvField("feed_f0", "Feed rate F / F0 (L/h)", "0", 0.0, 100000.0),
    AdvField("feed_sf", "Feed substrate Sf (g/L)", "0", 0.0, 2000.0),
    AdvField("feed_mu", "Exponential feed constant (1/h)", "0", 0.0, 2.0),
    AdvField("feed_start_h", "Feed start (h)", "0", 0.0, 1000.0),
    AdvField("v_max", "Vmax: stop feeding at (L, blank = none)", "", 0.1, 1000000.0, true),
    AdvField("temperature", "Temperature (°C, blank = Topt)", "", -10.0, 120.0, true),
    AdvField("ph", "pH (blank = pHopt)", "", 0.0, 14.0, true),
    AdvField("dissolved_oxygen", "Dissolved O₂ (% air sat.)", "100", 0.0, 100.0),
)

val FEED_MODES = listOf("none" to "Batch (no feed)", "constant" to "Fed-batch: constant feed", "exponential" to "Fed-batch: exponential feed")

/** Core field key -> backend parameter name (the other keys are identical). */
val CORE_PARAM = mapOf("mu_max" to "mu_opt", "y_px" to "alpha", "duration" to "duration_hours")

fun fmtParam(v: Any?): String = when (v) {
    null -> ""
    is Number -> v.toDouble().let { d -> if (d == Math.rint(d) && Math.abs(d) < 1e12) d.toLong().toString() else d.toString() }
    else -> v.toString()
}

/** Field texts for a preset (preset parameter -> UI text); unknown keys fall back to the neutral defaults. */
fun presetValues(p: TwinPresetDto): Pair<Map<String, String>, String> {
    val out = mutableMapOf<String, String>()
    TWIN_FIELDS.forEach { f -> out[f.key] = fmtParam(p.params[CORE_PARAM[f.key] ?: f.key]).ifEmpty { f.default } }
    ADV_FIELDS.forEach { f -> out[f.key] = if (p.params.containsKey(f.key)) fmtParam(p.params[f.key]) else f.default }
    return out to (p.params["feed_mode"] as? String ?: "none")
}

/**
 * Builds the v2 request body from the form. With a preset only values the user CHANGED are sent (so the preset's own
 * profiles, e.g. a pH shift, keep working); optional fields that were cleared are listed in `clear`.
 */
fun buildTwinBody(
    values: Map<String, String>, feedMode: String, preset: String?, presetBase: Map<String, String>?, presetFeedMode: String?, batchId: Int?,
): Pair<Map<String, Any>?, String?> {
    val body = mutableMapOf<String, Any>()
    val clear = mutableListOf<String>()
    val num = mutableMapOf<String, Double>()
    fun changed(key: String) = presetBase == null || values[key]?.trim() != presetBase[key]?.trim()
    for (f in TWIN_FIELDS) {
        val v = values[f.key]?.trim()?.toDoubleOrNull() ?: return null to "${f.label} must be a number."
        if (v < f.min || v > f.max) return null to "${f.label} must be between ${f.min} and ${f.max}."
        num[CORE_PARAM[f.key] ?: f.key] = v
        if (changed(f.key)) body[CORE_PARAM[f.key] ?: f.key] = v
    }
    for (f in ADV_FIELDS) {
        val raw = values[f.key]?.trim().orEmpty()
        if (raw.isEmpty()) {
            if (!f.optional) return null to "${f.label} is required."
            if (presetBase != null && changed(f.key) && f.key in setOf("ki", "kr", "v_max", "temperature", "ph")) clear += f.key
            continue
        }
        val v = raw.toDoubleOrNull() ?: return null to "${f.label} must be a number."
        if (v < f.min || v > f.max) return null to "${f.label} must be between ${f.min} and ${f.max}."
        num[f.key] = v
        if (changed(f.key)) body[f.key] = v
    }
    if (num["t_min"]!! >= num["t_opt"]!! || num["t_opt"]!! >= num["t_max"]!!) return null to "Temperature cardinals need Tmin < Topt < Tmax."
    if (num["ph_min"]!! >= num["ph_opt"]!! || num["ph_opt"]!! >= num["ph_max"]!!) return null to "pH cardinals need pHmin < pHopt < pHmax."
    if (num["dt"]!! > num["duration_hours"]!!) return null to "Step dt must not exceed the duration."
    if (num["duration_hours"]!! / num["dt"]!! > 2000) return null to "Too many integration steps; increase dt or reduce the duration."
    if (feedMode != "none" && ((num["feed_f0"] ?: 0.0) <= 0.0 || (num["feed_sf"] ?: 0.0) <= 0.0)) return null to "Fed-batch needs feed rate and feed substrate > 0."
    if (presetBase == null || feedMode != presetFeedMode) body["feed_mode"] = feedMode
    if (preset != null) body["preset"] = preset
    if (batchId != null) body["batch_id"] = batchId
    if (clear.isNotEmpty()) body["clear"] = clear
    return body to null
}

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

    init { loadLists() }

    fun loadLists() = viewModelScope.launch {
        when (val r = repo.twinPresets()) {
            is ApiResult.Success -> _s.update { it.copy(presets = r.data.presets, presetsError = null) }
            is ApiResult.Error -> _s.update { it.copy(presetsError = r.message) }
        }
        when (val r = repo.batches(1, "", "", "", "", "", pageSize = 100)) {
            is ApiResult.Success -> _s.update { it.copy(batches = r.data.results.filter { b -> b.status != "planned" }) }
            is ApiResult.Error -> Unit
        }
    }.let { }

    fun simulate(body: Map<String, Any>) {
        viewModelScope.launch {
            _s.update { it.copy(loading = true, error = null) }
            when (val r = repo.simulateV2(body)) {
                is ApiResult.Success -> _s.update { it.copy(loading = false, error = null, result = r.data) }
                is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message) }
            }
        }
    }

    fun fail(message: String) = _s.update { it.copy(error = message) }
}

const val TWIN_EQUATIONS = """μ = μopt · fT(T) · fpH(pH) · S/(Ks + S + S²/Ki) · DO/(K_O + DO) · a(t)
fT, fpH: Rosso cardinal models (0 at Tmin/Tmax, 1 at Topt); a(t): Baranyi lag
dX/dt = (μ − kd)·X − D·X      D = F/V
dS/dt = −(μ/Yxs + ms)·X + D·(Sf − S)
dP/dt = (α·μ + β)·X · Kr/(Kr + S) − D·P
dV/dt = F (constant or F0·e^(g·t))
Solved with RK4 (automatic sub-steps for stiff fed-batch). Full definitions: docs/SCIENCE.md."""

@Composable
fun TwinScreen(vm: TwinViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    val values = remember { mutableStateMapOf<String, String>().apply { TWIN_FIELDS.forEach { put(it.key, it.default) }; ADV_FIELDS.forEach { put(it.key, it.default) } } }
    var feedMode by remember { mutableStateOf("none") }
    var preset by remember { mutableStateOf("") }
    var presetBase by remember { mutableStateOf<Map<String, String>?>(null) }
    var presetFeed by remember { mutableStateOf<String?>(null) }
    var batchId by remember { mutableStateOf("") }
    var advanced by remember { mutableStateOf(false) }
    var equations by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize().background(NavyBackground).verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        AppTopBar()
        Text("Digital Twin", color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("twin_title_text"))
        Text("Environment-aware kinetics, RK4 solver", color = TextMuted, modifier = Modifier.testTag("twin_subtitle_text"))
        Illustration(com.ferovia.app.R.drawable.ill_twin, Modifier.fillMaxWidth().height(110.dp))
        PhotoCard(com.ferovia.app.R.drawable.photo_microscope, "Growth kinetics: from cells to curves", "twin_photo_image", height = 100.dp)

        if (s.presets.isNotEmpty()) {
            FeroviaDropdown(
                "Preset", preset, listOf("" to "Custom (neutral Monod)") + s.presets.map { it.key to it.label }, "twin_preset_dropdown",
                onSelect = { key ->
                    preset = key
                    val p = s.presets.firstOrNull { it.key == key }
                    if (p == null) { presetBase = null; presetFeed = null; TWIN_FIELDS.forEach { values[it.key] = it.default }; ADV_FIELDS.forEach { values[it.key] = it.default }; feedMode = "none" }
                    else { val (vals, fm) = presetValues(p); vals.forEach { (k, v) -> values[k] = v }; presetBase = vals; presetFeed = fm; feedMode = fm }
                },
            )
            s.presets.firstOrNull { it.key == preset }?.let {
                LegendText(it.description + " Literature-style values, not fitted.", tag = "twin_preset_description_text")
            }
        } else s.presetsError?.let { LegendText("Presets unavailable: $it", color = CoralAccent, tag = "twin_presets_error_text") }

        FeroviaDropdown(
            "Measured batch", batchId, listOf("" to "None (use parameters)") + s.batches.map { it.id.toString() to "${it.batchCode} – ${it.name}" },
            "twin_batch_dropdown", onSelect = { batchId = it },
        )
        if (batchId.isNotEmpty()) LegendText("Initial conditions and T / pH / DO follow the batch's measured readings; measurements are overlaid on the curves.", tag = "twin_batch_note_text")

        TWIN_FIELDS.forEach { f ->
            FeroviaTextField(values[f.key] ?: "", { values[f.key] = it }, f.label, "twin_${f.key}_input", keyboardType = KeyboardType.Decimal)
        }
        OutlinedButton(onClick = { advanced = !advanced }, modifier = Modifier.fillMaxWidth().testTag("twin_advanced_toggle_btn")) {
            Text(if (advanced) "Hide advanced parameters" else "Advanced parameters (T, pH, O₂, lag, feed…)", color = TextPrimary)
        }
        if (advanced) {
            FeroviaDropdown("Mode", feedMode, FEED_MODES, "twin_feed_mode_dropdown", onSelect = { feedMode = it })
            ADV_FIELDS.forEach { f ->
                FeroviaTextField(values[f.key] ?: "", { values[f.key] = it }, f.label, "twin_adv_${f.key}_input", keyboardType = KeyboardType.Decimal)
            }
        }
        OutlinedButton(onClick = { equations = !equations }, modifier = Modifier.fillMaxWidth().testTag("twin_equations_toggle_btn")) {
            Text(if (equations) "Hide model equations" else "Show model equations", color = TextPrimary)
        }
        if (equations) LegendText(TWIN_EQUATIONS, color = TextSecondary, tag = "twin_equations_text")

        FeroviaPrimaryButton("Run simulation", "twin_run_btn", {
            val (body, err) = buildTwinBody(values, feedMode, preset.ifEmpty { null }, presetBase, presetFeed, batchId.toIntOrNull())
            if (body == null) vm.fail(err ?: "Invalid input.") else vm.simulate(body)
        }, loading = s.loading)
        s.error?.let { FeroviaErrorBanner(it, "twin_error_banner") }
        s.result?.let { r ->
            val sum = r.summary
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                KpiCard("Final biomass X", "%.3f".format(sum.finalX), "twin_final_x_card", Modifier.weight(1f), TealPrimary)
                KpiCard("Final substrate S", "%.3f".format(sum.finalS), "twin_final_s_card", Modifier.weight(1f), AmberAccent)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                KpiCard("Final product P", "%.3f".format(sum.finalP), "twin_final_p_card", Modifier.weight(1f), VioletAccent)
                KpiCard("Peak growth rate μ", "%.4f".format(sum.peakGrowthRate), "twin_peak_mu_card", Modifier.weight(1f), CoralAccent)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                KpiCard("Productivity (g/L/h)", sum.productivity?.let { "%.3f".format(it) } ?: "–", "twin_productivity_card", Modifier.weight(1f), SkySecondary)
                KpiCard("Yp/s mass (g/g)", sum.ypS?.let { "%.3f".format(it) } ?: "–", "twin_yps_card", Modifier.weight(1f), StatusSuccess)
            }
            KpiCard("Final volume (L)", "%.2f".format(sum.finalV), "twin_final_v_card", accent = SkySecondary)
            SectionTitle("X (biomass), S (substrate), P (product) vs time", "twin_chart_title_text")
            val m = r.measured
            SimChart(
                r.timeHours,
                listOf(SimSeries("X", ChartPalette[0], r.biomass), SimSeries("S", ChartPalette[1], r.substrate), SimSeries("P", ChartPalette[2], r.product)),
                if (m == null) emptyList() else listOf(
                    MeasuredPoints("X measured", ChartPalette[0], m.timeHours, m.biomass),
                    MeasuredPoints("S measured", ChartPalette[1], m.timeHours, m.substrate),
                    MeasuredPoints("P measured", ChartPalette[2], m.timeHours, m.product),
                ),
                "twin_chart",
            )
            LegendText("Lines: X teal, S amber, P violet (g/L) over ${sum.points} points" + (if (m != null) ". Dots = measured readings." else ""), tag = "twin_legend_text")
            r.fit?.let { f ->
                LegendText("Model vs measured (RMSE, g/L, ${f.n} readings): X ${fmtOrDash(f.rmseX)} · S ${fmtOrDash(f.rmseS)} · P ${fmtOrDash(f.rmseP)}", color = TextSecondary, tag = "twin_fit_text")
            }
            SectionTitle("Growth rate μ (1/h) and lag factor", "twin_mu_title_text")
            SimChart(r.timeHours, listOf(SimSeries("μ", ChartPalette[3], r.mu), SimSeries("lag a(t)", ChartPalette[0], r.lagFactor)), emptyList(), "twin_mu_chart")
            LegendText("μ coral, Baranyi lag factor teal. Inputs: ${when (r.inputsSource) { "readings" -> "measured readings"; "batch_fields" -> "batch fields"; else -> "parameters" }}", tag = "twin_mu_legend_text")
        }
    }
}

private fun fmtOrDash(v: Double?) = if (v == null) "–" else "%.3f".format(v)
