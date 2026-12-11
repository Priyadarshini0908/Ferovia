package com.ferovia.app.ui.screens.dashboard

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ferovia.app.data.remote.dto.AnalyticsBatchDto
import com.ferovia.app.data.remote.dto.AnalyticsDto
import com.ferovia.app.data.remote.dto.EnvelopeDto
import com.ferovia.app.data.remote.dto.GlossaryDto
import com.ferovia.app.data.remote.dto.OrganismAnalyticsDto
import com.ferovia.app.ui.components.*
import com.ferovia.app.ui.theme.*

val ANALYTICS_VARIABLES = listOf(
    "product_g_l" to "Product (g/L)",
    "biomass_g_l" to "Biomass X (g/L)",
    "glucose_g_l" to "Glucose (g/L)",
    "od600" to "OD600 (AU)",
    "temperature" to "Temperature (°C)",
    "ph" to "pH",
    "dissolved_oxygen" to "Dissolved O₂ (%)",
)

fun fmt(v: Double?, nd: Int = 2, unit: String = ""): String =
    if (v == null) "–" else "%.${nd}f".format(v) + (if (unit.isEmpty()) "" else " $unit")

/** Per-organism KPI card value helpers (means are taken within ONE organism only). */
fun OrganismAnalyticsDto.mean(key: String): Double? = summary[key]?.mean

/**
 * Trajectories of each production batch over elapsed hours, drawn over the golden-batch envelope
 * (shaded min-max corridor + dashed mean). Gaps (null) break the line.
 */
@Composable
fun TrajectoryChart(
    hours: List<Double>,
    envelope: EnvelopeDto?,
    batches: List<AnalyticsBatchDto>,
    unit: String,
    tag: String,
    modifier: Modifier = Modifier,
) {
    val measurer = rememberTextMeasurer()
    val label = TextStyle(color = TextMuted, fontSize = 10.sp)
    val lines = batches.filter { !it.isGolden && it.hasReadings }
    val all = buildList {
        addAll(lines.flatMap { it.series })
        envelope?.let { addAll(it.min); addAll(it.max) }
    }.filterNotNull()
    Box(modifier.fillMaxWidth().height(230.dp).testTag(tag)) {
        if (all.isEmpty() || hours.size < 2) {
            Text("No readings yet", color = TextMuted, modifier = Modifier.align(Alignment.Center))
            return@Box
        }
        val lo0 = all.min(); val hi0 = all.max()
        val pad = ((hi0 - lo0).takeIf { it > 1e-9 } ?: 1.0) * 0.08
        val lo = lo0 - pad; val hi = hi0 + pad
        Canvas(Modifier.fillMaxSize()) {
            val left = 44.dp.toPx(); val bottom = 22.dp.toPx(); val top = 6.dp.toPx(); val right = 8.dp.toPx()
            val w = size.width - left - right; val h = size.height - top - bottom
            val x0 = hours.first(); val x1 = hours.last()
            fun px(x: Double) = left + ((x - x0) / (x1 - x0)).toFloat() * w
            fun py(y: Double) = top + (1f - ((y - lo) / (hi - lo)).toFloat()) * h
            // grid + y labels
            for (i in 0..3) {
                val v = lo + (hi - lo) * i / 3
                val y = py(v)
                drawLine(NavyBorder.copy(alpha = 0.6f), Offset(left, y), Offset(left + w, y), 1f)
                drawText(measurer, "%.1f".format(v), Offset(0f, y - 7.dp.toPx()), label)
            }
            for (i in 0..2) {
                val xv = x0 + (x1 - x0) * i / 2
                drawText(measurer, "%.0f h".format(xv), Offset(px(xv) - 10.dp.toPx(), size.height - bottom + 4.dp.toPx()), label)
            }
            // golden envelope band
            if (envelope != null) {
                val idx = hours.indices.filter { envelope.min.getOrNull(it) != null && envelope.max.getOrNull(it) != null }
                if (idx.size >= 2) {
                    val band = Path().apply {
                        moveTo(px(hours[idx.first()]), py(envelope.max[idx.first()]!!))
                        idx.forEach { lineTo(px(hours[it]), py(envelope.max[it]!!)) }
                        idx.reversed().forEach { lineTo(px(hours[it]), py(envelope.min[it]!!)) }
                        close()
                    }
                    drawPath(band, SuccessBand)
                    val mean = Path()
                    var started = false
                    idx.forEach { i ->
                        val m = envelope.mean.getOrNull(i) ?: return@forEach
                        if (!started) { mean.moveTo(px(hours[i]), py(m)); started = true } else mean.lineTo(px(hours[i]), py(m))
                    }
                    drawPath(mean, StatusSuccess, style = Stroke(2.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(10f, 8f))))
                }
            }
            // batch trajectories
            lines.forEachIndexed { bi, b ->
                val color = ChartPalette[bi % ChartPalette.size]
                var path = Path(); var open = false
                b.series.forEachIndexed { i, v ->
                    if (v == null || i >= hours.size) {
                        if (open) { drawPath(path, color, style = Stroke(2.5.dp.toPx())); path = Path(); open = false }
                    } else if (!open) { path.moveTo(px(hours[i]), py(v)); open = true } else path.lineTo(px(hours[i]), py(v))
                }
                if (open) drawPath(path, color, style = Stroke(2.5.dp.toPx()))
            }
        }
    }
}

private val SuccessBand = StatusSuccess.copy(alpha = 0.18f)

@Composable
fun AnalyticsSection(
    data: AnalyticsDto?,
    organism: String,
    variable: String,
    loading: Boolean,
    error: String?,
    onOrganism: (String) -> Unit,
    onVariable: (String) -> Unit,
    onGlossary: () -> Unit,
    onRetry: () -> Unit,
) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
        SectionTitle("Process analytics (per organism)", "dashboard_analytics_title_text")
        TextButton(onClick = onGlossary, modifier = Modifier.testTag("dashboard_glossary_btn")) {
            Icon(Icons.Filled.MenuBook, contentDescription = null, tint = TealPrimary, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(4.dp)); Text("Glossary", color = TealPrimary)
        }
    }
    if (error != null && data == null) { LoadState(loading, error, "dashboard_analytics", onRetry); return }
    val organisms = data?.organisms.orEmpty()
    if (organisms.isEmpty()) { if (!loading) EmptyState("No process data yet. Add readings to a batch.", "dashboard_analytics_empty_text"); return }
    val org = organisms.firstOrNull { it.organism == organism } ?: organisms.first()
    FeroviaDropdown("Organism", org.organism, organisms.map { it.organism to it.organism }, "dashboard_organism_dropdown", onOrganism)
    LegendText("KPIs are averaged only within ${org.organism}${if (org.product.isNotEmpty()) " (product: ${org.product})" else ""}: ${org.summary["titre"]?.n ?: 0} production batches, ${org.goldenCount} golden reference batches; organisms are never mixed.${org.bestBatch?.let { " Best past batch: ${it.batchCode} (${fmt(it.titre, 2)} g/L)." } ?: ""}", tag = "dashboard_analytics_note_text")
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        KpiCard("Yp/s (g/g)", fmt(org.mean("yp_s"), 3), "dashboard_yps_card", Modifier.weight(1f), TealPrimary, Icons.Filled.Science)
        KpiCard("Yx/s (g/g)", fmt(org.mean("yx_s"), 3), "dashboard_yxs_card", Modifier.weight(1f), VioletAccent, Icons.Filled.Spa)
    }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        KpiCard("Titre (g/L)", fmt(org.mean("titre"), 2), "dashboard_titre_card", Modifier.weight(1f), AmberAccent, Icons.Filled.Opacity)
        KpiCard("Productivity (g/L/h)", fmt(org.mean("productivity"), 3), "dashboard_qp_card", Modifier.weight(1f), SkySecondary, Icons.Filled.Speed)
    }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        KpiCard("% of theoretical Yp/s", if (org.theoreticalYps == null) "n/a" else fmt(org.mean("pct_of_theoretical"), 1), "dashboard_pcttheo_card", Modifier.weight(1f), StatusSuccess, Icons.Filled.VerifiedUser)
        KpiCard("Substrate conversion (%)", fmt(org.mean("substrate_conversion_pct"), 1), "dashboard_conv_card", Modifier.weight(1f), SkySecondary, Icons.Filled.Opacity)
    }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        KpiCard("Max μ observed (1/h)", fmt(org.mean("max_mu_obs"), 3), "dashboard_mumax_card", Modifier.weight(1f), CoralAccent, Icons.Filled.Speed)
        KpiCard("Doubling time (h)", fmt(org.mean("doubling_time_h"), 2), "dashboard_td_card", Modifier.weight(1f), VioletAccent, Icons.Filled.Spa)
    }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        KpiCard("Time in spec (%)", fmt(org.mean("pct_in_spec_overall"), 1), "dashboard_inspec_card", Modifier.weight(1f), StatusSuccess, Icons.Filled.VerifiedUser)
        KpiCard("Mean |ΔT| (°C) / |ΔpH|", "${fmt(org.mean("mean_abs_dev_temperature"), 2)} / ${fmt(org.mean("mean_abs_dev_ph"), 2)}", "dashboard_dev_card", Modifier.weight(1f), CoralAccent, Icons.Filled.CompareArrows)
    }
    SectionTitle("Trajectory vs golden envelope", "dashboard_trajectory_title_text")
    FeroviaDropdown("Variable", variable, ANALYTICS_VARIABLES, "dashboard_variable_dropdown", onVariable)
    TrajectoryChart(org.hours, org.envelope, org.batches, data?.unit ?: "", "dashboard_trajectory_chart")
    val lines = org.batches.filter { !it.isGolden && it.hasReadings }
    LegendText(
        (if (org.envelope != null) "Green band = golden min–max, dashed = golden mean.  " else "No golden batch for this organism.  ") +
            lines.mapIndexed { i, b -> "${b.batchCode}" }.joinToString("  "),
        tag = "dashboard_trajectory_legend_text",
    )
    SectionTitle("Batches in ${org.organism}", "dashboard_batch_kpis_title_text")
    org.batches.forEachIndexed { i, b ->
        Surface(color = NavySurface, shape = androidx.compose.foundation.shape.RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth().testTag("dashboard_batch_${i}_row")) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(b.batchCode, color = TealPrimary, style = MaterialTheme.typography.titleSmall)
                    if (b.isGolden) Text("★ golden", color = AmberAccent, style = MaterialTheme.typography.labelSmall, modifier = Modifier.testTag("dashboard_batch_${i}_golden_text"))
                    StatusChip(b.status, "dashboard_batch_${i}_status_chip")
                }
                if (!b.hasReadings) Text("No readings", color = TextMuted, style = MaterialTheme.typography.bodySmall)
                else {
                    Text("Yp/s ${fmt(b.kpis.ypS, 3)} g/g · Yx/s ${fmt(b.kpis.yxS, 3)} g/g · titre ${fmt(b.kpis.titre, 2)} g/L · Qp ${fmt(b.kpis.productivity, 3)} g/L/h · conversion ${fmt(b.kpis.conversionPct, 1)} % · μmax obs ${fmt(b.kpis.maxMuObs, 3)} 1/h${if (b.kpis.biomassEstimated) " · biomass estimated from OD600" else ""}${if (b.kpis.frozen) " · frozen at completion" else ""}", color = TextSecondary, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("dashboard_batch_${i}_kpi_text"))
                    if (b.kpis.checkData) Text("⚠ Check data: " + b.kpis.checkDataReasons.joinToString(" "), color = CoralAccent, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("dashboard_batch_${i}_check_text"))
                    Text("In spec ${fmt(b.spec.pctOverall, 1)} % · max |ΔT| ${fmt(b.spec.maxDevTemperature, 1)} °C · max |ΔpH| ${fmt(b.spec.maxDevPh, 2)}", color = TextMuted, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("dashboard_batch_${i}_spec_text"))
                }
            }
        }
    }
}

@Composable
fun GlossaryDialog(glossary: GlossaryDto?, loading: Boolean, error: String?, onClose: () -> Unit) {
    AlertDialog(
        onDismissRequest = onClose,
        modifier = Modifier.testTag("glossary_dialog"),
        title = { Text("Glossary", modifier = Modifier.testTag("glossary_title_text")) },
        text = {
            when {
                glossary != null -> LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.heightIn(max = 420.dp)) {
                    itemsIndexed(glossary.terms) { i, t ->
                        Column(Modifier.testTag("glossary_item_${i}_text")) {
                            Text(t.term + if (t.unit.isNotEmpty()) "  [${t.unit}]" else "", color = TealPrimary, style = MaterialTheme.typography.titleSmall)
                            Text(t.definition, color = TextSecondary, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
                loading -> CircularProgressIndicator(Modifier.testTag("glossary_loading_indicator"))
                else -> Text(error ?: "Could not load the glossary.", color = CoralAccent, modifier = Modifier.testTag("glossary_error_banner"))
            }
        },
        confirmButton = { TextButton(onClick = onClose, modifier = Modifier.testTag("glossary_close_btn")) { Text("Close") } },
    )
}
