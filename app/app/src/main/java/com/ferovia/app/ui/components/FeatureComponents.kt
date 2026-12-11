package com.ferovia.app.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.ferovia.app.ui.theme.*
import com.patrykandpatrick.vico.compose.axis.horizontal.rememberBottomAxis
import com.patrykandpatrick.vico.compose.axis.vertical.rememberStartAxis
import com.patrykandpatrick.vico.compose.chart.Chart
import com.patrykandpatrick.vico.compose.chart.column.columnChart
import com.patrykandpatrick.vico.compose.chart.line.lineChart
import com.patrykandpatrick.vico.core.entry.ChartEntryModelProducer
import com.patrykandpatrick.vico.core.entry.FloatEntry

@Composable
fun KpiCard(label: String, value: String, tag: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(14.dp))
            .background(NavySurface)
            .border(1.dp, NavyBorder, RoundedCornerShape(14.dp))
            .padding(14.dp)
            .semantics(mergeDescendants = true) {}
            .testTag(tag),
    ) {
        Text(label, style = MaterialTheme.typography.labelMedium, color = TextMuted)
        Text(value, style = MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.Bold), color = TealPrimary)
    }
}

@Composable
fun SectionTitle(text: String, tag: String) {
    Text(
        text, style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.SemiBold),
        color = TextPrimary, modifier = Modifier.padding(top = 8.dp).testTag(tag),
    )
}

/** Loading / error+retry wrapper used by every data screen. */
@Composable
fun LoadState(loading: Boolean, error: String?, tagPrefix: String, onRetry: () -> Unit) {
    if (loading) {
        Box(Modifier.fillMaxWidth().padding(16.dp), contentAlignment = Alignment.Center) {
            CircularProgressIndicator(color = TealPrimary, modifier = Modifier.testTag("${tagPrefix}_loading_indicator"))
        }
    }
    if (error != null) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            FeroviaErrorBanner(message = error, tag = "${tagPrefix}_error_banner")
            OutlinedButton(
                onClick = onRetry,
                modifier = Modifier.defaultMinSize(minHeight = 48.dp).testTag("${tagPrefix}_retry_btn"),
            ) { Text("Retry", color = TealPrimary) }
        }
    }
}

@Composable
fun FeroviaDropdown(
    label: String,
    selectedValue: String,
    options: List<Pair<String, String>>, // value to display
    tag: String,
    onSelect: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    var open by remember { mutableStateOf(false) }
    val shown = options.firstOrNull { it.first == selectedValue }?.second ?: selectedValue
    Box(modifier) {
        OutlinedButton(
            onClick = { open = true },
            shape = RoundedCornerShape(12.dp),
            modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 56.dp).testTag(tag),
        ) { Text("$label: $shown", color = TextPrimary) }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            options.forEach { (value, display) ->
                DropdownMenuItem(
                    text = { Text(display) },
                    onClick = { open = false; onSelect(value) },
                    modifier = Modifier.testTag("${tag}_option_${value.ifEmpty { "all" }}_btn"),
                )
            }
        }
    }
}

@Composable
fun SeverityChip(severity: String, tag: String) {
    val c = when (severity) { "critical" -> StatusCritical; "warning" -> StatusWarning; else -> StatusInfo }
    Box(
        Modifier.clip(RoundedCornerShape(50)).background(c.copy(alpha = 0.18f))
            .border(1.dp, c, RoundedCornerShape(50)).padding(horizontal = 10.dp, vertical = 3.dp).testTag(tag),
    ) { Text(severity.uppercase(), color = c, style = MaterialTheme.typography.labelMedium.copy(fontWeight = FontWeight.Bold)) }
}

private fun entries(values: List<Double>): List<FloatEntry> =
    values.mapIndexed { i, v -> FloatEntry(i.toFloat(), v.toFloat()) }

/** Multi-series line chart (Vico). Each series is a list of y values indexed by x position. */
@Composable
fun FeroviaLineChart(series: List<List<Double>>, tag: String, modifier: Modifier = Modifier) {
    val producer = remember { ChartEntryModelProducer() }
    LaunchedEffect(series) {
        if (series.isNotEmpty() && series.all { it.isNotEmpty() }) {
            producer.setEntries(series.map { entries(it) })
        }
    }
    Box(modifier.fillMaxWidth().height(200.dp).testTag(tag)) {
        if (series.isNotEmpty() && series.all { it.isNotEmpty() }) {
            Chart(
                chart = lineChart(),
                chartModelProducer = producer,
                startAxis = rememberStartAxis(),
                bottomAxis = rememberBottomAxis(),
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Text("No data", color = TextMuted, modifier = Modifier.align(Alignment.Center))
        }
    }
}

@Composable
fun FeroviaBarChart(values: List<Double>, tag: String, modifier: Modifier = Modifier) {
    val producer = remember { ChartEntryModelProducer() }
    LaunchedEffect(values) { if (values.isNotEmpty()) producer.setEntries(listOf(entries(values))) }
    Box(modifier.fillMaxWidth().height(200.dp).testTag(tag)) {
        if (values.isNotEmpty()) {
            Chart(
                chart = columnChart(),
                chartModelProducer = producer,
                startAxis = rememberStartAxis(),
                bottomAxis = rememberBottomAxis(),
                modifier = Modifier.fillMaxSize(),
            )
        } else Text("No data", color = TextMuted, modifier = Modifier.align(Alignment.Center))
    }
}

@Composable
fun LegendText(text: String, color: Color = TextMuted, tag: String) {
    Text(text, color = color, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag(tag))
}
