package com.ferovia.app.ui.screens.twin

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ferovia.app.ui.theme.NavyBorder
import com.ferovia.app.ui.theme.TextMuted

data class SimSeries(val label: String, val color: Color, val values: List<Double?>, val dashed: Boolean = false)
data class MeasuredPoints(val label: String, val color: Color, val times: List<Double>, val values: List<Double?>)

/** Simulated curves (lines) with measured readings overlaid as dots, over elapsed hours. */
@Composable
fun SimChart(
    hours: List<Double>,
    series: List<SimSeries>,
    measured: List<MeasuredPoints>,
    tag: String,
    modifier: Modifier = Modifier,
) {
    val measurer = rememberTextMeasurer()
    val label = TextStyle(color = TextMuted, fontSize = 10.sp)
    val vals = series.flatMap { it.values }.filterNotNull() + measured.flatMap { it.values }.filterNotNull()
    Box(modifier.fillMaxWidth().height(220.dp).testTag(tag)) {
        if (vals.isEmpty() || hours.size < 2) {
            Text("No data", color = TextMuted, modifier = Modifier.align(Alignment.Center))
            return@Box
        }
        val lo0 = vals.min().coerceAtMost(0.0); val hi0 = vals.max()
        val pad = ((hi0 - lo0).takeIf { it > 1e-9 } ?: 1.0) * 0.06
        val lo = lo0; val hi = hi0 + pad
        Canvas(Modifier.fillMaxSize()) {
            val left = 44.dp.toPx(); val bottom = 22.dp.toPx(); val top = 6.dp.toPx(); val right = 8.dp.toPx()
            val w = size.width - left - right; val h = size.height - top - bottom
            val x0 = hours.first(); val x1 = hours.last()
            fun px(x: Double) = left + ((x - x0) / (x1 - x0)).toFloat() * w
            fun py(y: Double) = top + (1f - ((y - lo) / (hi - lo)).toFloat()) * h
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
            series.forEach { s ->
                val path = Path(); var started = false
                s.values.forEachIndexed { i, v ->
                    if (v != null && i < hours.size) {
                        if (!started) { path.moveTo(px(hours[i]), py(v)); started = true } else path.lineTo(px(hours[i]), py(v))
                    }
                }
                drawPath(path, s.color, style = Stroke(2.5.dp.toPx(), pathEffect = if (s.dashed) androidx.compose.ui.graphics.PathEffect.dashPathEffect(floatArrayOf(14f, 10f)) else null))
            }
            measured.forEach { m ->
                m.times.forEachIndexed { i, t ->
                    val v = m.values.getOrNull(i) ?: return@forEachIndexed
                    if (t in x0..x1) {
                        drawCircle(Color.White, 5.dp.toPx(), Offset(px(t), py(v)))
                        drawCircle(m.color, 3.5.dp.toPx(), Offset(px(t), py(v)))
                    }
                }
            }
        }
    }
}
