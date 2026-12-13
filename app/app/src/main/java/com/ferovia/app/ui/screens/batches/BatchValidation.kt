package com.ferovia.app.ui.screens.batches

import com.ferovia.app.data.remote.dto.BatchRequest

/** Numeric field spec: key, label, min, max, default (mirrors backend validators). */
data class NumField(val key: String, val label: String, val min: Double, val max: Double, val default: String)

val BATCH_NUM_FIELDS = listOf(
    NumField("volume", "Volume (L)", 0.1, 500000.0, "500"),
    NumField("target_temp", "Target temperature (°C)", 0.0, 100.0, "30"),
    NumField("current_temp", "Current temperature (°C)", -10.0, 120.0, "30"),
    NumField("target_ph", "Target pH", 0.0, 14.0, "5.5"),
    NumField("current_ph", "Current pH", 0.0, 14.0, "5.5"),
    NumField("do", "Dissolved oxygen (%)", 0.0, 100.0, "45"),
    NumField("substrate", "Substrate (g/L)", 0.0, 1000.0, "20"),
    NumField("biomass", "Biomass (g/L)", 0.0, 500.0, "1"),
    NumField("yield", "Product titre (g/L), derived from samples (read-only)", 0.0, 500.0, "0"),
)

/** Science fields added with the organism-aware model: initial substrate and biomass (units in the label). */
val BATCH_SCI_FIELDS = listOf(
    NumField("s0", "Initial substrate S0 (g/L)", 0.0, 1000.0, "20"),
    NumField("x0", "Initial biomass X0 (g/L)", 0.0, 500.0, "1"),
)

val BATCH_MODES = listOf("batch" to "Batch", "fed-batch" to "Fed-batch (not modelled)")

/** Sample entry: key, label with unit, min, max, required. */
data class SampleField(val key: String, val label: String, val min: Double, val max: Double, val required: Boolean = false)

val SAMPLE_FIELDS = listOf(
    SampleField("time_h", "Time (h)", 0.0, 5000.0, true),
    SampleField("biomass_g_l", "Biomass (g DCW/L)", 0.0, 500.0),
    SampleField("od600", "OD600 (AU, → estimated biomass)", 0.0, 1000.0),
    SampleField("substrate_g_l", "Substrate (g/L)", 0.0, 1000.0),
    SampleField("product_g_l", "Product (g/L)", 0.0, 500.0),
)

sealed class SampleResult {
    data class Ok(val request: com.ferovia.app.data.remote.dto.SampleRequest) : SampleResult()
    data class Invalid(val message: String) : SampleResult()
}

/** Validates the add-sample form; an OD600-only entry is sent with method OD600 (the backend marks the biomass "estimated"). */
fun validateSample(values: Map<String, String>): SampleResult {
    val d = mutableMapOf<String, Double>()
    for (f in SAMPLE_FIELDS) {
        val raw = values[f.key]?.trim().orEmpty()
        if (raw.isEmpty()) { if (f.required) return SampleResult.Invalid("${f.label} is required."); continue }
        val v = raw.toDoubleOrNull() ?: return SampleResult.Invalid("${f.label} must be a number.")
        if (v < f.min || v > f.max) return SampleResult.Invalid("${f.label} must be between ${f.min} and ${f.max}.")
        d[f.key] = v
    }
    if (d["biomass_g_l"] == null && d["od600"] == null)
        return SampleResult.Invalid("Enter biomass (g DCW/L) or OD600: either one is enough. Substrate and product are optional.")
    val method = when { d["biomass_g_l"] != null -> "DCW"; d["od600"] != null -> "OD600"; else -> null }
    return SampleResult.Ok(com.ferovia.app.data.remote.dto.SampleRequest(d["time_h"]!!, d["biomass_g_l"], d["od600"], method, d["substrate_g_l"], d["product_g_l"]))
}

/** PATCH body for an edited sample: blank measurements are sent as explicit nulls so they can be cleared (Gson would drop them). */
fun sampleEditJson(r: com.ferovia.app.data.remote.dto.SampleRequest): String {
    fun n(v: Double?) = v?.toString() ?: "null"
    fun q(v: String?) = if (v == null) "null" else "\"$v\""
    return "{\"time_h\":${r.timeH},\"biomass_g_l\":${n(r.biomassGL)},\"od600\":${n(r.od600)},\"biomass_method\":${q(r.biomassMethod)}," +
        "\"substrate_g_l\":${n(r.substrateGL)},\"product_g_l\":${n(r.productGL)}}"
}

sealed class FormResult {
    data class Ok(val request: BatchRequest) : FormResult()
    data class Invalid(val message: String) : FormResult()
}

fun validateBatchForm(
    code: String, name: String, organism: String, status: String, notes: String, nums: Map<String, String>,
    substrateName: String = "", mode: String = "batch", organismRef: Int? = null,
): FormResult {
    if (code.isBlank()) return FormResult.Invalid("Batch code is required.")
    if (code.trim().length > 40) return FormResult.Invalid("Batch code must be at most 40 characters.")
    if (name.isBlank()) return FormResult.Invalid("Batch name is required.")
    if (organism.isBlank()) return FormResult.Invalid("Organism is required.")
    val v = mutableMapOf<String, Double>()
    for (f in BATCH_NUM_FIELDS) {
        val d = nums[f.key]?.trim()?.toDoubleOrNull()
            ?: return FormResult.Invalid("${f.label} must be a number.")
        if (d < f.min || d > f.max) return FormResult.Invalid("${f.label} must be between ${f.min} and ${f.max}.")
        v[f.key] = d
    }
    // S0 / X0 are optional for callers that do not collect them (the backend then derives them from the current values)
    val sci = mutableMapOf<String, Double>()
    for (f in BATCH_SCI_FIELDS) {
        val raw = nums[f.key]?.trim().orEmpty()
        if (raw.isEmpty()) continue
        val d = raw.toDoubleOrNull() ?: return FormResult.Invalid("${f.label} must be a number.")
        if (d < f.min || d > f.max) return FormResult.Invalid("${f.label} must be between ${f.min} and ${f.max}.")
        sci[f.key] = d
    }
    return FormResult.Ok(
        BatchRequest(
            code.trim(), name.trim(), organism.trim(), status,
            v["volume"]!!, v["target_temp"]!!, v["current_temp"]!!, v["target_ph"]!!, v["current_ph"]!!,
            v["do"]!!, v["substrate"]!!, v["biomass"]!!, v["yield"]!!, notes.trim(),
            organismRef, substrateName.trim().ifBlank { null }, sci["s0"], sci["x0"], mode,
        )
    )
}
