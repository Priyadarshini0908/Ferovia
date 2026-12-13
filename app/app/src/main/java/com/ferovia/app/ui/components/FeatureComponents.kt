package com.ferovia.app.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.foundation.Image
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.sp
import com.ferovia.app.R
import com.patrykandpatrick.vico.compose.axis.axisGuidelineComponent
import com.patrykandpatrick.vico.compose.axis.axisLabelComponent
import com.patrykandpatrick.vico.compose.axis.axisLineComponent
import com.patrykandpatrick.vico.compose.chart.line.lineSpec
import com.patrykandpatrick.vico.compose.component.lineComponent
import com.patrykandpatrick.vico.core.axis.AxisPosition
import com.patrykandpatrick.vico.core.axis.formatter.AxisValueFormatter
import com.patrykandpatrick.vico.core.chart.column.ColumnChart
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId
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

/**
 * Reloads data every time the screen (re)enters the foreground. ViewModels survive navigation, so loading only in
 * `init` left lists stale after saving/deleting/editing (e.g. a newly created batch missing from the list).
 */
@Composable
fun ReloadOnResume(action: () -> Unit) {
    val current by rememberUpdatedState(action)
    androidx.lifecycle.compose.LifecycleEventEffect(androidx.lifecycle.Lifecycle.Event.ON_RESUME) { current() }
}

@Composable
fun KpiCard(label: String, value: String, tag: String, modifier: Modifier = Modifier, accent: Color = TealPrimary, icon: androidx.compose.ui.graphics.vector.ImageVector? = null) {
    val shape = RoundedCornerShape(16.dp)
    Column(
        modifier = modifier
            .clip(shape)
            .background(Brush.linearGradient(listOf(accent.copy(alpha = 0.55f), NavySurface)))
            .border(1.dp, accent.copy(alpha = 0.6f), shape)
            .padding(14.dp)
            .semantics(mergeDescendants = true) {}
            .testTag(tag),
    ) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text(label, style = MaterialTheme.typography.labelMedium, color = TextSecondary)
            if (icon != null) Icon(icon, contentDescription = null, tint = accent, modifier = Modifier.size(20.dp))
        }
        Text(value, style = MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.Bold), color = TextPrimary)
    }
}

/** Status-coloured pill (planned / active / paused / completed / aborted). */
@Composable
fun StatusChip(status: String, tag: String, modifier: Modifier = Modifier) {
    val c = statusColor(status)
    Box(
        modifier.clip(RoundedCornerShape(50)).background(c.copy(alpha = 0.18f))
            .border(1.dp, c, RoundedCornerShape(50)).padding(horizontal = 10.dp, vertical = 3.dp).testTag(tag),
    ) { Text(status.uppercase(), color = c, style = MaterialTheme.typography.labelSmall.copy(fontWeight = FontWeight.Bold)) }
}

/** Decorative illustration (no contentDescription: not exposed to accessibility / test trees). */
@Composable
fun Illustration(resId: Int, modifier: Modifier = Modifier) {
    Image(painterResource(resId), contentDescription = null, modifier = modifier)
}

@Composable
fun EmptyState(text: String, tag: String) {
    Column(Modifier.fillMaxWidth().padding(vertical = 16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Illustration(R.drawable.ill_empty, Modifier.size(width = 160.dp, height = 120.dp))
        Text(text, color = TextMuted, modifier = Modifier.padding(top = 8.dp).testTag(tag))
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

/** A popup or dialog is its own window and does not inherit the root's testTagsAsResourceId. */
@OptIn(androidx.compose.ui.ExperimentalComposeUiApi::class)
fun Modifier.exposeTestTags() = semantics { testTagsAsResourceId = true }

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
        DropdownMenu(expanded = open, onDismissRequest = { open = false }, modifier = Modifier.exposeTestTags()) {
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

@Composable
private fun axisText() = axisLabelComponent(color = TextMuted, textSize = 10.sp)

/** Multi-series line chart (Vico). Each series is a list of y values indexed by x position. */
@Composable
fun FeroviaLineChart(series: List<List<Double>>, tag: String, modifier: Modifier = Modifier, colors: List<Color> = ChartPalette) {
    val producer = remember { ChartEntryModelProducer() }
    LaunchedEffect(series) {
        if (series.isNotEmpty() && series.all { it.isNotEmpty() }) {
            producer.setEntries(series.map { entries(it) })
        }
    }
    Box(modifier.fillMaxWidth().height(200.dp).testTag(tag)) {
        if (series.isNotEmpty() && series.all { it.isNotEmpty() }) {
            Chart(
                chart = lineChart(lines = series.indices.map { lineSpec(lineColor = colors[it % colors.size]) }),
                chartModelProducer = producer,
                startAxis = rememberStartAxis(label = axisText(), axis = axisLineComponent(color = NavyBorder, brush = null), guideline = axisGuidelineComponent(color = NavyBorder.copy(alpha = 0.5f))),
                bottomAxis = rememberBottomAxis(label = axisText(), axis = axisLineComponent(color = NavyBorder, brush = null), guideline = null),
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Text("No data", color = TextMuted, modifier = Modifier.align(Alignment.Center))
        }
    }
}

/**
 * Bar chart with one named bar per category (x-axis shows [labels]) and one colour per bar.
 * Vico colours columns per series, so each bar is its own series, stacked at its own x position.
 */
@Composable
fun FeroviaBarChart(labels: List<String>, values: List<Double>, colors: List<Color>, tag: String, modifier: Modifier = Modifier) {
    val producer = remember { ChartEntryModelProducer() }
    LaunchedEffect(values) {
        if (values.isNotEmpty()) {
            producer.setEntries(values.indices.map { bar ->
                values.indices.map { x -> FloatEntry(x.toFloat(), if (x == bar) values[x].toFloat() else 0f) }
            })
        }
    }
    val formatter = remember(labels) {
        AxisValueFormatter<AxisPosition.Horizontal.Bottom> { v, _ -> labels.getOrNull(v.toInt())?.replaceFirstChar { it.uppercase() } ?: "" }
    }
    Box(modifier.fillMaxWidth().height(220.dp).testTag(tag)) {
        if (values.isNotEmpty()) {
            Chart(
                chart = columnChart(
                    columns = values.indices.map { lineComponent(color = colors[it % colors.size], thickness = 28.dp) },
                    mergeMode = ColumnChart.MergeMode.Stack,
                ),
                chartModelProducer = producer,
                startAxis = rememberStartAxis(label = axisText(), axis = axisLineComponent(color = NavyBorder, brush = null), guideline = axisGuidelineComponent(color = NavyBorder.copy(alpha = 0.5f))),
                bottomAxis = rememberBottomAxis(label = axisText(), valueFormatter = formatter, axis = axisLineComponent(color = NavyBorder, brush = null), guideline = null),
                modifier = Modifier.fillMaxSize(),
            )
        } else Text("No data", color = TextMuted, modifier = Modifier.align(Alignment.Center))
    }
}

@Composable
fun LegendText(text: String, color: Color = TextMuted, tag: String) {
    Text(text, color = color, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag(tag))
}
