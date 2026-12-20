package com.ferovia.app.ui.components

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.ui.geometry.isSpecified
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import com.ferovia.app.R
import com.ferovia.app.data.repository.FeroviaRepository
import com.ferovia.app.ui.theme.*
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.delay
import javax.inject.Inject

@HiltViewModel
class SyncViewModel @Inject constructor(val repo: FeroviaRepository) : ViewModel()

/**
 * Live sync: while this screen is visible (lifecycle STARTED) ask the server every [intervalMs] whether anything
 * changed (GET /api/sync/, ETag/304, a few hundred bytes). When the token changes - e.g. the web app edited a
 * batch - [onChanged] is invoked so the screen refetches. Pauses automatically in the background.
 */
@Composable
fun LivePoll(intervalMs: Long = 5000, onChanged: () -> Unit) {
    val vm: SyncViewModel = hiltViewModel()
    val latest by rememberUpdatedState(onChanged)
    val owner = LocalLifecycleOwner.current
    LaunchedEffect(owner) {
        var seen: String? = null
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (true) {
                val t = vm.repo.syncToken()
                if (t != null) {
                    if (seen != null && t != seen) latest()
                    seen = t
                }
                delay(intervalMs)
            }
        }
    }
}

/** Small "Synced just now" chip; turns amber when offline / showing saved data. */
@Composable
fun SyncIndicator(modifier: Modifier = Modifier) {
    val vm: SyncViewModel = hiltViewModel()
    val at by vm.repo.syncedAt.collectAsStateWithLifecycle()
    val online by vm.repo.online.collectAsStateWithLifecycle()
    val cached by vm.repo.showingCache.collectAsStateWithLifecycle()
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) { while (true) { delay(1000); now = System.currentTimeMillis() } }
    val secs = ((now - at) / 1000).coerceAtLeast(0)
    val (text, color) = when {
        !online && cached -> "Offline - showing saved data" to AmberAccent
        !online -> "Offline" to CoralAccent
        at == 0L -> "Syncing..." to TextMuted
        secs < 5 -> "Synced just now" to StatusSuccess
        secs < 60 -> "Synced ${secs}s ago" to TealPrimary
        else -> "Synced ${secs / 60} min ago" to AmberAccent
    }
    Row(modifier.testTag("sync_status_text"), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(Modifier.size(8.dp).clip(CircleShape).background(color))
        Text(text, color = color, style = MaterialTheme.typography.labelSmall)
    }
}

/** Logo + gradient "Ferovia" wordmark. */
@Composable
fun Wordmark(modifier: Modifier = Modifier) {
    Row(modifier.testTag("app_wordmark"), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Image(painterResource(R.drawable.ic_logo), contentDescription = null, modifier = Modifier.height(30.dp))
        Text(
            "Ferovia",
            style = TextStyle(
                brush = Brush.linearGradient(listOf(TealPrimary, VioletAccent, CoralAccent)),
                fontSize = 22.sp, fontWeight = FontWeight.Bold, fontFamily = PoppinsFamily,
            ),
        )
    }
}

/** Header row used on the main screens: wordmark on the left, live-sync status on the right. */
@Composable
fun AppTopBar() {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
        Wordmark()
        SyncIndicator()
    }
}

/**
 * Decorative illustration banner. Shown in full: width fills the screen (up to 640 dp) and the height follows the image's own
 * aspect ratio with ContentScale.Fit, so nothing is cropped. `height` is kept only for source compatibility and is ignored.
 */
@Composable
fun SectionBanner(illustration: Int, tag: String, modifier: Modifier = Modifier, @Suppress("UNUSED_PARAMETER") height: androidx.compose.ui.unit.Dp = 0.dp) {
    val painter = painterResource(illustration)
    val size = painter.intrinsicSize
    val ratio = if (size.isSpecified && size.height > 0f) size.width / size.height else 16f / 7f
    // Landscape: the screen is short, and a full-width banner at its aspect ratio would fill the whole height and push
    // the title and list out of the non-scrolling screens (Batches, Alerts). Use a slim fixed-height strip (still Fit, nothing cropped).
    val landscape = androidx.compose.ui.platform.LocalConfiguration.current.orientation ==
        android.content.res.Configuration.ORIENTATION_LANDSCAPE
    val shape = if (landscape) modifier.fillMaxWidth().height(56.dp)
                else modifier.fillMaxWidth().widthIn(max = 640.dp).aspectRatio(ratio)
    Image(
        painter, contentDescription = null, contentScale = ContentScale.Fit,
        modifier = shape.clip(RoundedCornerShape(16.dp)).testTag(tag),
    )
}

/** Photo card with a navy gradient scrim and a caption. */
@Composable
fun PhotoCard(photo: Int, caption: String, tag: String, modifier: Modifier = Modifier, @Suppress("UNUSED_PARAMETER") height: androidx.compose.ui.unit.Dp = 0.dp) {
    // The photos are 800x450 (16:9): the box takes that ratio and the image is Fit, so the whole photo is visible (no Crop).
    Box(modifier.fillMaxWidth().widthIn(max = 640.dp).aspectRatio(16f / 9f).clip(RoundedCornerShape(16.dp)).testTag(tag)) {
        Image(painterResource(photo), contentDescription = null, contentScale = ContentScale.Fit, modifier = Modifier.fillMaxSize())
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(NavyBackground.copy(alpha = 0f), NavyBackground.copy(alpha = 0.92f)))))
        Text(caption, color = TextPrimary, style = MaterialTheme.typography.titleSmall, modifier = Modifier.align(Alignment.BottomStart).padding(12.dp))
    }
}
