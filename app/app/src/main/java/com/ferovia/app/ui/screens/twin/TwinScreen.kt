package com.ferovia.app.ui.screens.twin

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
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
    val whatIf: com.ferovia.app.data.remote.dto.TwinWhatIfDto? = null,
    val whatIfLoading: Boolean = false,
    val whatIfError: String? = null,
    val organisms: List<com.ferovia.app.data.remote.dto.OrganismDto> = emptyList(),
    val useBatchNote: String? = null,
    val useBatchError: String? = null,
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

/** Extended-model parameters (shown only when the extended model is selected). Blank = null/none where `optional`. */
data class AdvField(val key: String, val label: String, val default: String, val min: Double, val max: Double, val optional: Boolean = false)

val ADV_FIELDS = listOf(
    AdvField("t_min", "Tmin (°C)", "5", -10.0, 100.0),
    AdvField("t_opt", "Topt (°C)", "30", -10.0, 100.0),
    AdvField("t_max", "Tmax (°C)", "45", -10.0, 120.0),
    AdvField("lag_h", "Lag λ (h, 0 = none): α(t) = 1 − e^(−t/λ)", "0", 0.0, 200.0),
    AdvField("kd", "Death kd (1/h)", "0", 0.0, 5.0),
    AdvField("ms", "Maintenance m (g S/g X/h)", "0", 0.0, 5.0),
    AdvField("beta", "b non-growth product (g P/g X/h)", "0", 0.0, 5.0),
    AdvField("temperature", "Constant temperature (°C, blank = Topt or batch readings)", "", -10.0, 120.0, true),
)

val MODEL_CHOICES = listOf("base" to "Base: Monod", "extended" to "Extended: lag, T, death, maintenance, Luedeking-Piret")

/** What-if slider: backend key, label, lower/upper bound as a multiple of the baseline (temperature: absolute offset in deg C). */
data class WhatIfSlider(val key: String, val label: String, val lo: Double, val hi: Double, val extendedOnly: Boolean = false)

val WHATIF_SLIDERS = listOf(
    WhatIfSlider("s0", "S0 (g/L)", 0.25, 3.0),
    WhatIfSlider("x0", "X0 (g/L)", 0.25, 4.0),
    WhatIfSlider("temperature", "Temperature (°C, extended model)", -10.0, 10.0, extendedOnly = true),
    WhatIfSlider("mu_opt", "μmax (1/h)", 0.25, 2.0),
    WhatIfSlider("ks", "Ks (g/L)", 0.25, 4.0),
    WhatIfSlider("y_xs", "Yxs (g/g)", 0.5, 1.5),
)

/** Slider range [lo, hi] for a baseline value. */
fun whatIfRange(sl: WhatIfSlider, base: Double): Pair<Double, Double> =
    if (sl.key == "temperature") (base + sl.lo) to (base + sl.hi) else (base * sl.lo) to (base * sl.hi)

/** Core field key -> backend parameter name (the other keys are identical). */
val CORE_PARAM = mapOf("mu_max" to "mu_opt", "y_px" to "alpha", "duration" to "duration_hours")

fun fmtParam(v: Any?): String = when (v) {
    null -> ""
    is Number -> v.toDouble().let { d -> if (d == Math.rint(d) && Math.abs(d) < 1e12) d.toLong().toString() else d.toString() }
    else -> v.toString()
}

/** Field texts for a preset (preset parameter -> UI text) and its model; unknown keys fall back to the defaults. */
fun presetValues(p: TwinPresetDto): Pair<Map<String, String>, String> {
    val out = mutableMapOf<String, String>()
    TWIN_FIELDS.forEach { f -> out[f.key] = fmtParam(p.params[CORE_PARAM[f.key] ?: f.key]).ifEmpty { f.default } }
    ADV_FIELDS.forEach { f -> out[f.key] = if (p.params.containsKey(f.key)) fmtParam(p.params[f.key]) else f.default }
    return out to (p.params["model"] as? String ?: "base")
}

/**
 * Builds the v2 request body from the form. With a preset only values the user CHANGED are sent; a cleared constant
 * temperature is listed in `clear`. Extended-only fields are validated and sent only for the extended model.
 */
fun buildTwinBody(
    values: Map<String, String>, model: String, preset: String?, presetBase: Map<String, String>?, presetModel: String?, batchId: Int?,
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
    if (model == "extended") {
        for (f in ADV_FIELDS) {
            val raw = values[f.key]?.trim().orEmpty()
            if (raw.isEmpty()) {
                if (!f.optional) return null to "${f.label} is required."
                if (presetBase != null && changed(f.key)) clear += f.key
                continue
            }
            val v = raw.toDoubleOrNull() ?: return null to "${f.label} must be a number."
            if (v < f.min || v > f.max) return null to "${f.label} must be between ${f.min} and ${f.max}."
            num[f.key] = v
            if (changed(f.key)) body[f.key] = v
        }
        if (num["t_min"]!! >= num["t_opt"]!! || num["t_opt"]!! >= num["t_max"]!!) return null to "Temperature cardinals need Tmin < Topt < Tmax."
    }
    if (num["dt"]!! > num["duration_hours"]!!) return null to "Step dt must not exceed the duration."
    if (num["duration_hours"]!! / num["dt"]!! > 2000) return null to "Too many integration steps; increase dt or reduce the duration."
    if (presetBase == null || model != presetModel) body["model"] = model
    if (preset != null) body["preset"] = preset
    if (batchId != null) body["batch_id"] = batchId
    if (clear.isNotEmpty()) body["clear"] = clear
    return body to null
}

/**
 * "Use this batch": field texts taken from the batch (S0, X0, constant temperature = its setpoint) and, when the batch has an
 * organism preset, that preset's typical kinetics (not fitted). Duration covers the last recorded sample.
 */
fun batchFillValues(b: BatchDto, o: com.ferovia.app.data.remote.dto.OrganismDto?, lastSampleH: Double): Map<String, String> {
    val out = mutableMapOf("temperature" to fmtParam(b.targetTemperature))
    b.s0?.let { out["s0"] = fmtParam(it) }; b.x0?.let { out["x0"] = fmtParam(it) }
    if (o != null) {
        out["mu_max"] = fmtParam(o.muMax); out["ks"] = fmtParam(o.ks); out["y_xs"] = fmtParam(o.yxs); out["y_px"] = fmtParam(o.ypx)
        out["t_min"] = fmtParam(o.tMin); out["t_opt"] = fmtParam(o.tOpt); out["t_max"] = fmtParam(o.tMax)
        out["lag_h"] = fmtParam(o.lagLambda); out["kd"] = fmtParam(o.kd); out["ms"] = fmtParam(o.m); out["beta"] = fmtParam(o.b)
    }
    if (lastSampleH > 0) out["duration"] = fmtParam(Math.min(500.0, Math.max(0.5, Math.ceil(lastSampleH))))
    return out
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
            is ApiResult.Success -> _s.update { it.copy(batches = r.data.results) }
            is ApiResult.Error -> Unit
        }
        (repo.organisms() as? ApiResult.Success)?.let { r -> _s.update { it.copy(organisms = r.data.results) } }
    }.let { }

    /** Loads S0, X0, T (+ organism kinetics, duration) of the batch; the caller applies the field values. */
    fun useBatch(batchId: Int, apply: (Map<String, String>, String) -> Unit) {
        viewModelScope.launch {
            val b = _s.value.batches.firstOrNull { it.id == batchId }
            if (b == null) { _s.update { it.copy(useBatchError = "Choose a measured batch first.", useBatchNote = null) }; return@launch }
            val o = _s.value.organisms.firstOrNull { it.id == b.organismRef }
            val samples = (repo.samples(batchId) as? ApiResult.Success)?.data
            val last = samples?.results?.maxOfOrNull { it.timeH } ?: 0.0
            val note = "Loaded from batch ${b.batchCode}: S0 ${b.s0?.let { fmtParam(it) } ?: "–"} g/L, X0 ${b.x0?.let { fmtParam(it) } ?: "–"} g/L, T ${fmtParam(b.targetTemperature)} °C" +
                (o?.let { "; ${it.name} typical kinetics (not fitted)" } ?: "") + (if (last > 0) "; duration ${Math.ceil(last).toInt()} h to cover ${samples?.count} sample(s)" else "") +
                ". Samples are overlaid as dots after you run the simulation (extended model)."
            _s.update { it.copy(useBatchNote = note, useBatchError = null) }
            apply(batchFillValues(b, o, last), "extended")
        }
    }

    fun simulate(body: Map<String, Any>) {
        viewModelScope.launch {
            _s.update { it.copy(loading = true, error = null) }
            when (val r = repo.simulateV2(body)) {
                is ApiResult.Success -> _s.update { it.copy(loading = false, error = null, result = r.data) }
                is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message) }
            }
        }
    }

    fun whatIf(body: Map<String, Any>) {
        viewModelScope.launch {
            _s.update { it.copy(whatIfLoading = true, whatIfError = null) }
            when (val r = repo.whatIf(body)) {
                is ApiResult.Success -> _s.update { it.copy(whatIfLoading = false, whatIf = r.data) }
                is ApiResult.Error -> _s.update { it.copy(whatIfLoading = false, whatIfError = r.message) }
            }
        }
    }

    fun fail(message: String) = _s.update { it.copy(error = message) }
}

const val TWIN_EQUATIONS = """Base:     μ = μmax·S/(Ks+S);  dX/dt = μX;  dS/dt = −μX/Yxs;  dP/dt = Ypx·μX
Extended: α(t) = 1 − e^(−t/λ);  μ = μmax(T)·S/(Ks+S)·α(t)
          dX/dt = (μ − kd)X;  dS/dt = −μX/Yxs − mX;  dP/dt = a·μX + b·X
μmax(T): Rosso cardinal temperature model (0 outside Tmin..Tmax, μopt at Topt).
Batch mode only. pH and dissolved oxygen are NOT part of the model.
S is clamped at 0: growth and maintenance stop, death continues. Solved with RK4. See docs/SCIENCE.md."""

@Composable
fun TwinScreen(vm: TwinViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    val values = remember { mutableStateMapOf<String, String>().apply { TWIN_FIELDS.forEach { put(it.key, it.default) }; ADV_FIELDS.forEach { put(it.key, it.default) } } }
    var model by remember { mutableStateOf("base") }
    var preset by remember { mutableStateOf("") }
    var presetBase by remember { mutableStateOf<Map<String, String>?>(null) }
    var presetModel by remember { mutableStateOf<String?>(null) }
    var batchId by remember { mutableStateOf("") }
    var advanced by remember { mutableStateOf(false) }
    var equations by remember { mutableStateOf(false) }
    var lastBody by remember { mutableStateOf<Map<String, Any>?>(null) }

    Column(Modifier.fillMaxSize().background(NavyBackground).verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        AppTopBar()
        Text("Kinetic Simulator", color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("twin_title_text"))
        Text("Batch-mode Monod kinetics, RK4 solver. Parameters are not fitted to data.", color = TextMuted, modifier = Modifier.testTag("twin_subtitle_text"))
        Illustration(com.ferovia.app.R.drawable.ill_twin, Modifier.fillMaxWidth().height(110.dp))
        PhotoCard(com.ferovia.app.R.drawable.photo_microscope, "Growth kinetics: from cells to curves", "twin_photo_image", height = 100.dp)

        if (s.presets.isNotEmpty()) {
            FeroviaDropdown(
                "Preset", preset, listOf("" to "Custom (base Monod)") + s.presets.map { it.key to it.label }, "twin_preset_dropdown",
                onSelect = { key ->
                    preset = key
                    val p = s.presets.firstOrNull { it.key == key }
                    if (p == null) { presetBase = null; presetModel = null; TWIN_FIELDS.forEach { values[it.key] = it.default }; ADV_FIELDS.forEach { values[it.key] = it.default }; model = "base" }
                    else { val (vals, pm) = presetValues(p); vals.forEach { (k, v) -> values[k] = v }; presetBase = vals; presetModel = pm; model = pm }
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
        OutlinedButton(onClick = {
            vm.useBatch(batchId.toIntOrNull() ?: -1) { vals, m ->
                preset = ""; presetBase = null; presetModel = null
                TWIN_FIELDS.forEach { values[it.key] = it.default }; ADV_FIELDS.forEach { values[it.key] = it.default }
                vals.forEach { (k, v) -> values[k] = v }; model = m; advanced = true
            }
        }, modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("twin_use_batch_btn")) { Text("Use this batch", color = TealPrimary) }
        s.useBatchNote?.let { LegendText(it, tag = "twin_use_batch_text") }
        s.useBatchError?.let { FeroviaErrorBanner(it, "twin_use_batch_error_banner") }
        if (batchId.isNotEmpty()) LegendText("Initial conditions and temperature follow the batch's recorded readings (extended model); recorded samples are overlaid on the curves. pH and DO are not used.", tag = "twin_batch_note_text")

        TWIN_FIELDS.forEach { f ->
            FeroviaTextField(values[f.key] ?: "", { values[f.key] = it }, f.label, "twin_${f.key}_input", keyboardType = KeyboardType.Decimal)
        }
        OutlinedButton(onClick = { advanced = !advanced }, modifier = Modifier.fillMaxWidth().testTag("twin_advanced_toggle_btn")) {
            Text(if (advanced) "Hide model options" else "Model options (base / extended)", color = TextPrimary)
        }
        if (advanced) {
            FeroviaDropdown("Model", model, MODEL_CHOICES, "twin_model_dropdown", onSelect = { model = it })
            if (model == "extended") ADV_FIELDS.forEach { f ->
                FeroviaTextField(values[f.key] ?: "", { values[f.key] = it }, f.label, "twin_adv_${f.key}_input", keyboardType = KeyboardType.Decimal)
            }
        }
        OutlinedButton(onClick = { equations = !equations }, modifier = Modifier.fillMaxWidth().testTag("twin_equations_toggle_btn")) {
            Text(if (equations) "Hide model equations" else "Show model equations", color = TextPrimary)
        }
        if (equations) LegendText(TWIN_EQUATIONS, color = TextSecondary, tag = "twin_equations_text")

        FeroviaPrimaryButton("Run simulation", "twin_run_btn", {
            val (body, err) = buildTwinBody(values, model, preset.ifEmpty { null }, presetBase, presetModel, batchId.toIntOrNull())
            if (body == null) vm.fail(err ?: "Invalid input.") else { lastBody = body; vm.simulate(body) }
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
                KpiCard("Productivity (g/L·h)", sum.productivity?.let { "%.3f".format(it) } ?: "–", "twin_productivity_card", Modifier.weight(1f), SkySecondary)
                KpiCard("Yp/s (g/g)", sum.ypS?.let { "%.3f".format(it) } ?: "–", "twin_yps_card", Modifier.weight(1f), StatusSuccess)
            }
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
            LegendText("Lines: X teal, S amber, P violet (g/L) over ${sum.points} points" + (if (m != null) ". Dots = recorded samples." else ""), tag = "twin_legend_text")
            r.fit?.let { f ->
                LegendText("Model vs measured (RMSE, g/L, ${f.n} readings): X ${fmtOrDash(f.rmseX)} · S ${fmtOrDash(f.rmseS)} · P ${fmtOrDash(f.rmseP)}", color = TextSecondary, tag = "twin_fit_text")
            }
            SectionTitle("Specific growth rate μ (1/h)", "twin_mu_title_text")
            SimChart(r.timeHours, listOf(SimSeries("μ", ChartPalette[3], r.mu)), emptyList(), "twin_mu_chart")
            LegendText("μ in 1/h (coral). Inputs: ${when (r.inputsSource) { "readings" -> "measured readings"; "batch_fields" -> "batch fields"; else -> "parameters" }}", tag = "twin_mu_legend_text")

            // ---- what-if: baseline vs changed S0, X0, T, mu_max, Ks, Yxs ----
            SectionTitle("What-if simulator", "twin_whatif_title_text")
            LegendText("Move a slider and run: dashed = what-if, solid = baseline. Model predictions with unfitted parameters, not forecasts. pH and DO are not in the model.", tag = "twin_whatif_note_text")
            val ext = (r.parameters["model"] as? String) == "extended"
            val wi = remember(r) { mutableStateMapOf<String, Float>() }
            val changed = mutableMapOf<String, Any>()
            WHATIF_SLIDERS.forEach { sl ->
                val base = (r.parameters[sl.key] as? Number)?.toDouble() ?: (r.parameters["t_opt"] as? Number)?.toDouble()
                if (base == null || (sl.extendedOnly && !ext)) return@forEach
                val (lo, hi) = whatIfRange(sl, base)
                val v = wi[sl.key]?.toDouble() ?: base
                if (Math.abs(v - base) > 1e-9) changed[sl.key] = v
                Text("${sl.label}: %.3f (baseline %.3f)".format(v, base), color = TextSecondary, modifier = Modifier.testTag("twin_whatif_${sl.key}_value_text"))
                Slider(value = v.toFloat(), onValueChange = { wi[sl.key] = it }, valueRange = lo.toFloat()..hi.toFloat(), modifier = Modifier.testTag("twin_whatif_${sl.key}_slider"))
            }
            FeroviaPrimaryButton("Run what-if", "twin_whatif_run_btn", {
                val b = lastBody
                if (b == null) vm.fail("Run the simulation first.")
                else if (changed.isEmpty()) vm.fail("Move at least one slider.")
                else vm.whatIf(b + ("whatif" to changed))
            }, loading = s.whatIfLoading)
            s.whatIfError?.let { FeroviaErrorBanner(it, "twin_whatif_error_banner") }
            s.whatIf?.let { w ->
                SimChart(
                    w.baseline.timeHours,
                    listOf(
                        SimSeries("X", ChartPalette[0], w.baseline.biomass), SimSeries("P", ChartPalette[2], w.baseline.product),
                        SimSeries("X what-if", ChartPalette[0], w.whatif.biomass, dashed = true), SimSeries("P what-if", ChartPalette[2], w.whatif.product, dashed = true),
                    ),
                    emptyList(), "twin_whatif_chart",
                )
                val d = w.delta
                LegendText(
                    "Change vs baseline: final titre ${fmtSigned(d.titre)} g/L (${fmtSigned(d.titrePct)} %) · productivity ${fmtSigned(d.productivity)} g/L·h · time to 95 % substrate use ${fmtSigned(d.timeTo95)} h",
                    color = TextSecondary, tag = "twin_whatif_delta_text",
                )
            }
        }
    }
}

private fun fmtOrDash(v: Double?) = if (v == null) "–" else "%.3f".format(v)

private fun fmtSigned(v: Double?) = if (v == null) "–" else "%+.3f".format(v)
