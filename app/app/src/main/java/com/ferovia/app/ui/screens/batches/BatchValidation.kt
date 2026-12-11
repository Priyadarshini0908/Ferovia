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

sealed class FormResult {
    data class Ok(val request: BatchRequest) : FormResult()
    data class Invalid(val message: String) : FormResult()
}

fun validateBatchForm(
    code: String, name: String, organism: String, status: String, notes: String, nums: Map<String, String>,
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
    return FormResult.Ok(
        BatchRequest(
            code.trim(), name.trim(), organism.trim(), status,
            v["volume"]!!, v["target_temp"]!!, v["current_temp"]!!, v["target_ph"]!!, v["current_ph"]!!,
            v["do"]!!, v["substrate"]!!, v["biomass"]!!, v["yield"]!!, notes.trim(),
        )
    )
}
