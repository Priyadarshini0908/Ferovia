package com.ferovia.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable

private val FeroviaDarkColorScheme = darkColorScheme(
    primary = TealPrimary,
    onPrimary = TealOnPrimary,
    secondary = SkySecondary,
    onSecondary = NavyBackground,
    tertiary = IndigoTertiary,
    background = NavyBackground,
    onBackground = TextPrimary,
    surface = NavySurface,
    onSurface = TextPrimary,
    surfaceVariant = NavySurfaceVariant,
    onSurfaceVariant = TextSecondary,
    outline = NavyBorder,
    error = StatusCritical,
    onError = TextPrimary,
)

@Composable
fun FeroviaTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = FeroviaDarkColorScheme,
        typography = FeroviaTypography,
        content = content,
    )
}
