package com.ferovia.app.ui.screens.organisms

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import com.ferovia.app.data.remote.dto.OrganismDto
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

/** Editable numeric fields of an organism preset: backend key, label with unit, getter. */
data class OrgField(val key: String, val label: String, val get: (OrganismDto) -> Double)

val ORG_FIELDS = listOf(
    OrgField("t_min", "Tmin (°C)") { it.tMin }, OrgField("t_opt", "Topt (°C)") { it.tOpt }, OrgField("t_max", "Tmax (°C)") { it.tMax },
    OrgField("ph_min", "pH min") { it.phMin }, OrgField("ph_opt", "pH opt") { it.phOpt }, OrgField("ph_max", "pH max") { it.phMax },
    OrgField("do_min", "DO min (%)") { it.doMin }, OrgField("mu_max", "μmax (1/h)") { it.muMax }, OrgField("ks", "Ks (g/L)") { it.ks },
    OrgField("yxs", "Yxs (g/g)") { it.yxs }, OrgField("ypx", "Ypx (g/g)") { it.ypx }, OrgField("kd", "kd (1/h)") { it.kd },
    OrgField("m", "m (g/g/h)") { it.m }, OrgField("b", "b (g/g/h)") { it.b }, OrgField("lag_lambda", "Lag λ (h)") { it.lagLambda },
)

val ALERT_LIMIT_KEYS = setOf("t_min", "t_max", "ph_min", "ph_max", "do_min")

/** Parses the edit form; null + message when a value is not a number. */
fun parseOrganismEdit(values: Map<String, String>, fields: List<OrgField> = ORG_FIELDS): Pair<Map<String, Any>?, String?> {
    val out = mutableMapOf<String, Any>()
    for (f in fields) {
        out[f.key] = values[f.key]?.trim()?.toDoubleOrNull() ?: return null to "${f.label} must be a number."
    }
    return out to null
}

data class OrganismsState(val loading: Boolean = true, val error: String? = null, val items: List<OrganismDto> = emptyList(), val saved: String? = null)

@HiltViewModel
class OrganismsViewModel @Inject constructor(private val repo: FeroviaRepository) : ViewModel() {
    private val _s = MutableStateFlow(OrganismsState())
    val state: StateFlow<OrganismsState> = _s.asStateFlow()
    init { load() }

    fun load() { viewModelScope.launch {
        _s.update { it.copy(loading = true, error = null) }
        when (val r = repo.organisms()) {
            is ApiResult.Success -> _s.update { it.copy(loading = false, items = r.data.results) }
            is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message) }
        }
    } }

    fun save(o: OrganismDto, body: Map<String, Any>) { viewModelScope.launch {
        _s.update { it.copy(error = null, saved = null) }
        when (val r = repo.updateOrganism(o.id, body)) {
            is ApiResult.Success -> _s.update { st -> st.copy(saved = "${o.name} saved.", items = st.items.map { if (it.id == o.id) r.data else it }) }
            is ApiResult.Error -> _s.update { it.copy(error = r.message) }
        }
    } }

    fun fail(m: String) = _s.update { it.copy(error = m, saved = null) }
}

@Composable
fun OrganismsScreen(onBack: () -> Unit, editAll: Boolean = true, vm: OrganismsViewModel = hiltViewModel()) {
    val fields = if (editAll) ORG_FIELDS else ORG_FIELDS.filter { it.key in ALERT_LIMIT_KEYS }
    val s by vm.state.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize().background(NavyBackground).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(onBack, Modifier.defaultMinSize(minHeight = 48.dp).testTag("organisms_back_btn")) { Text("Back", color = TealPrimary) }
        Text("Organism presets", color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("organisms_title_text"))
        LegendText("Typical textbook values used as defaults and alert limits. Edit them for your strain.", tag = "organisms_note_text")
        LoadState(s.loading, s.error, "organisms") { vm.load() }
        s.saved?.let { Text(it, color = StatusSuccess, modifier = Modifier.testTag("organisms_saved_text")) }
        s.items.forEachIndexed { i, o ->
            val vals = remember(o) { mutableStateMapOf<String, String>().apply { ORG_FIELDS.forEach { f -> put(f.key, f.get(o).toString()) } } }
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(NavySurface).padding(12.dp).testTag("organisms_item_${i}_card"), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(o.name, color = TextPrimary, style = MaterialTheme.typography.titleSmall)
                fields.forEach { f -> FeroviaTextField(vals[f.key] ?: "", { vals[f.key] = it }, f.label, "organisms_item_${i}_${f.key}_input", keyboardType = KeyboardType.Decimal) }
                FeroviaPrimaryButton("Save", "organisms_item_${i}_save_btn", {
                    val (body, err) = parseOrganismEdit(vals, fields)
                    if (body == null) vm.fail(err ?: "Invalid input.") else vm.save(o, body)
                })
            }
        }
    }
}
