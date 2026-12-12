package com.ferovia.app.ui.screens.afie

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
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
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import javax.inject.Inject

data class AfieField(val key: String, val label: String, val default: String, val min: Double, val max: Double)

val AFIE_FIELDS = listOf(
    AfieField("current_temp", "Current temperature (°C)", "30", -10.0, 120.0),
    AfieField("target_temp", "Target temperature (°C)", "30", 0.0, 100.0),
    AfieField("current_ph", "Current pH", "5.5", 0.0, 14.0),
    AfieField("target_ph", "Target pH", "5.5", 0.0, 14.0),
    AfieField("do", "Dissolved oxygen (%)", "45", 0.0, 100.0),
    AfieField("elapsed", "Elapsed hours", "0", 0.0, 1000.0),
)

fun parseAfieInputs(v: Map<String, String>): Pair<Map<String, Double>?, String?> {
    val d = mutableMapOf<String, Double>()
    for (f in AFIE_FIELDS) {
        val x = v[f.key]?.trim()?.toDoubleOrNull() ?: return null to "${f.label} must be a number."
        if (x < f.min || x > f.max) return null to "${f.label} must be between ${f.min} and ${f.max}."
        d[f.key] = x
    }
    return d to null
}

data class AfieState(
    val loading: Boolean = false, val error: String? = null,
    val result: AfieEvaluateResponse? = null,
    val aiLoading: Boolean = false, val ai: AiRecommendResponse? = null, val aiError: String? = null,
)

@HiltViewModel
class AfieViewModel @Inject constructor(private val repo: FeroviaRepository) : ViewModel() {
    private val _s = MutableStateFlow(AfieState())
    val state: StateFlow<AfieState> = _s.asStateFlow()

    fun evaluate(v: Map<String, String>) {
        val (d, err) = parseAfieInputs(v)
        if (d == null) { _s.update { it.copy(error = err) }; return }
        viewModelScope.launch {
            _s.update { it.copy(loading = true, error = null) }
            val r = repo.afie(AfieEvaluateRequest(d["current_temp"]!!, d["target_temp"]!!, d["current_ph"]!!, d["target_ph"]!!, d["do"]!!, d["elapsed"]!!))
            when (r) {
                is ApiResult.Success -> _s.update { it.copy(loading = false, result = r.data) }
                is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message) }
            }
        }
    }

    fun recommend(v: Map<String, String>, organism: String) {
        val (d, err) = parseAfieInputs(v)
        if (d == null) { _s.update { it.copy(aiError = err) }; return }
        viewModelScope.launch {
            _s.update { it.copy(aiLoading = true, aiError = null) }
            val r = repo.ai(AiRecommendRequest(organism.ifBlank { "Saccharomyces cerevisiae" }.trim(), d["current_temp"]!!, d["target_temp"]!!,
                d["current_ph"]!!, d["target_ph"]!!, d["do"]!!, 20.0, 2.5))
            when (r) {
                is ApiResult.Success -> _s.update { it.copy(aiLoading = false, ai = r.data) }
                is ApiResult.Error -> _s.update { it.copy(aiLoading = false, aiError = r.message) }
            }
        }
    }
}

@Composable
fun AfieScreen(vm: AfieViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    val values = remember { mutableStateMapOf<String, String>().apply { AFIE_FIELDS.forEach { put(it.key, it.default) } } }
    var organism by remember { mutableStateOf("Saccharomyces cerevisiae") }
    Column(Modifier.fillMaxSize().background(NavyBackground).verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        AppTopBar()
        SectionBanner(com.ferovia.app.R.drawable.ill_afie, "afie_banner_image", height = 72.dp)
        Text("AFIE & AI", color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("afie_title_text"))
        Text("Deviation rules and yield recommendations", color = TextMuted, modifier = Modifier.testTag("afie_subtitle_text"))
        PhotoCard(com.ferovia.app.R.drawable.photo_lab, "Sensor-driven deviation checks", "afie_photo_image", height = 90.dp)
        AFIE_FIELDS.forEach { f ->
            FeroviaTextField(values[f.key] ?: "", { values[f.key] = it }, f.label, "afie_${f.key}_input", keyboardType = KeyboardType.Decimal)
        }
        FeroviaPrimaryButton("Evaluate", "afie_evaluate_btn", { vm.evaluate(values) }, loading = s.loading)
        s.error?.let { FeroviaErrorBanner(it, "afie_error_banner") }
        s.result?.let { r ->
            Text("Overall: ${r.overallStatus} (${r.findingsCount} findings)", color = TextPrimary,
                style = MaterialTheme.typography.titleMedium, modifier = Modifier.testTag("afie_overall_text"))
            r.findings.forEachIndexed { i, f ->
                Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(NavySurface).padding(12.dp).testTag("afie_finding_${i}_card")) {
                    SeverityChip(f.severity, "afie_finding_${i}_severity_text")
                    Text(f.title, color = TextPrimary, modifier = Modifier.testTag("afie_finding_${i}_title_text"))
                    Text(f.recommendation, color = TextMuted, style = MaterialTheme.typography.bodySmall)
                }
            }
        }
        SectionTitle("AI yield recommendation", "afie_ai_title_text")
        FeroviaTextField(organism, { organism = it }, "Organism", "afie_organism_input")
        FeroviaPrimaryButton("Get AI recommendation", "afie_ai_btn", { vm.recommend(values, organism) }, loading = s.aiLoading)
        s.aiError?.let { FeroviaErrorBanner(it, "afie_ai_error_banner") }
        s.ai?.let { a ->
            Text("Source: ${a.source}", color = TealPrimary, modifier = Modifier.testTag("afie_ai_source_text"))
            Text("Risk: ${a.riskLevel} • " + (a.predictedYieldGainPct?.let { "Model-estimated gain: $it%" } ?: "Predicted gain: not estimated (rule-based mode has no yield model)"), color = TextPrimary, modifier = Modifier.testTag("afie_ai_summary_text"))
            a.recommendations.forEachIndexed { i, r ->
                Text("• $r", color = TextSecondary, modifier = Modifier.testTag("afie_ai_rec_${i}_text"))
            }
        }
    }
}
