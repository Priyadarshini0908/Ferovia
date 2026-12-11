package com.ferovia.app.ui.theme

import androidx.compose.ui.graphics.Color

val NavyBackground = Color(0xFF060D26)
val NavySurface = Color(0xFF0E1738)
val NavySurfaceVariant = Color(0xFF16224D)
val NavyBorder = Color(0xFF24346E)

val TealPrimary = Color(0xFF2DD4BF)
val TealOnPrimary = Color(0xFF042F2E)
val SkySecondary = Color(0xFF38BDF8)
val IndigoTertiary = Color(0xFF818CF8)

val TextPrimary = Color(0xFFF8FAFC)
val TextSecondary = Color(0xFFCBD5E1)
val TextMuted = Color(0xFF94A3B8)

val StatusSuccess = Color(0xFF22C55E)
val StatusWarning = Color(0xFFF59E0B)
val StatusCritical = Color(0xFFEF4444)
val StatusInfo = Color(0xFF38BDF8)

// Vibrant accent palette (background stays navy #060D26)
val VioletAccent = Color(0xFFA78BFA)
val AmberAccent = Color(0xFFFBBF24)
val CoralAccent = Color(0xFFFB7185)

/** Batch status colours: planned / active / paused / completed / aborted. */
fun statusColor(status: String): Color = when (status.lowercase()) {
    "planned" -> SkySecondary
    "active" -> TealPrimary
    "paused" -> AmberAccent
    "completed" -> VioletAccent
    "aborted" -> CoralAccent
    else -> TextMuted
}

val ChartPalette = listOf(TealPrimary, AmberAccent, VioletAccent, CoralAccent)
