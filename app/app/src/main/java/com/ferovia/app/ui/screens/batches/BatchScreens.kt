package com.ferovia.app.ui.screens.batches

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import coil.compose.AsyncImage
import com.ferovia.app.BuildConfig
import com.ferovia.app.data.remote.dto.BatchDto
import com.ferovia.app.ui.components.*
import com.ferovia.app.ui.theme.*

private val STATUS_OPTIONS = listOf("" to "All") + BATCH_STATUSES.map { it to it.replaceFirstChar(Char::uppercase) }
private val FORM_STATUS_OPTIONS = BATCH_STATUSES.map { it to it.replaceFirstChar(Char::uppercase) }

private fun readUri(ctx: Context, uri: Uri): Triple<String, String, ByteArray>? = try {
    val name = ctx.contentResolver.query(uri, null, null, null, null)?.use { c ->
        val i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
        if (c.moveToFirst() && i >= 0) c.getString(i) else null
    } ?: "upload"
    val mime = ctx.contentResolver.getType(uri) ?: "application/octet-stream"
    val bytes = ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() }
    if (bytes == null) null else Triple(name, mime, bytes)
} catch (_: Exception) { null }

private fun mediaUrl(path: String?): String? = path?.let {
    if (it.startsWith("http")) it else BuildConfig.API_BASE_URL.trimEnd('/') + it
}

@Composable
fun BatchListScreen(
    onOpen: (Int) -> Unit,
    onCreate: () -> Unit,
    vm: BatchListViewModel = hiltViewModel(),
) {
    val s by vm.state.collectAsStateWithLifecycle()
    val session by vm.session.collectAsStateWithLifecycle()
    ReloadOnResume { vm.load() }
    LivePoll { vm.load() }
    val ctx = LocalContext.current
    val csvPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        uri?.let { u -> readUri(ctx, u)?.let { (n, _, b) -> vm.importCsv(n, b) } }
    }
    var showFilters by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize().background(NavyBackground).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        AppTopBar()
        SectionBanner(com.ferovia.app.R.drawable.ill_batches, "batches_banner_image", height = 64.dp)
        Text("Batches", color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("batches_title_text"))
        FeroviaTextField(s.search, vm::setSearch, "Search code, name, organism", "batches_search_input")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton({ showFilters = !showFilters }, Modifier.defaultMinSize(minHeight = 48.dp).testTag("batches_filter_toggle_btn")) {
                Text(if (showFilters) "Hide filters" else "Filters", color = TealPrimary)
            }
            if (session.canWrite) {
                Button({ onCreate() }, Modifier.defaultMinSize(minHeight = 48.dp).testTag("batches_add_btn"),
                    colors = ButtonDefaults.buttonColors(TealPrimary, TealOnPrimary)) { Text("Add") }
                OutlinedButton({ csvPicker.launch("*/*") }, Modifier.defaultMinSize(minHeight = 48.dp).testTag("batches_import_csv_btn")) {
                    Text("Import CSV", color = TealPrimary)
                }
            }
        }
        if (showFilters) {
            Column(Modifier.testTag("batches_filters_panel"), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                FeroviaDropdown("Status", s.status, STATUS_OPTIONS, "batches_status_dropdown", vm::setStatus)
                FeroviaTextField(s.organism, vm::setOrganism, "Organism", "batches_organism_input")
                FeroviaTextField(s.dateFrom, vm::setDateFrom, "Created from (YYYY-MM-DD)", "batches_date_from_input")
                FeroviaTextField(s.dateTo, vm::setDateTo, "Created to (YYYY-MM-DD)", "batches_date_to_input")
                OutlinedButton(vm::clearFilters, Modifier.defaultMinSize(minHeight = 48.dp).testTag("batches_clear_filters_btn")) {
                    Text("Clear filters", color = TealPrimary)
                }
            }
        }
        s.message?.let { Text(it, color = StatusSuccess, modifier = Modifier.testTag("batches_message_text")) }
        LoadState(s.loading, s.error, "batches") { vm.load() }
        Text("${s.count} batches", color = TextMuted, modifier = Modifier.testTag("batches_count_text"))
        if (!s.loading && s.error == null && s.items.isEmpty()) {
            EmptyState("No batches match.", "batches_empty_text")
        }
        androidx.compose.material3.pulltorefresh.PullToRefreshBox(isRefreshing = s.loading, onRefresh = { vm.load() }, modifier = Modifier.weight(1f)) {
            LazyColumn(Modifier.fillMaxSize().testTag("batches_list"), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                itemsIndexed(s.items, key = { _, b -> b.id }) { i, b -> BatchRow(i, b) { onOpen(b.id) } }
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
            OutlinedButton(vm::prevPage, enabled = s.page > 1, modifier = Modifier.defaultMinSize(minHeight = 48.dp).testTag("batches_prev_btn")) { Text("Prev") }
            Text("Page ${s.page}", color = TextSecondary, modifier = Modifier.testTag("batches_page_text"))
            OutlinedButton(vm::nextPage, enabled = s.hasNext, modifier = Modifier.defaultMinSize(minHeight = 48.dp).testTag("batches_next_btn")) { Text("Next") }
        }
    }
}

@Composable
private fun BatchRow(index: Int, b: BatchDto, onClick: () -> Unit) {
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(NavySurface)
            .clickable(onClick = onClick).padding(14.dp).testTag("batches_item_${index}_card"),
    ) {
        Text(b.batchCode, color = TealPrimary, style = MaterialTheme.typography.titleSmall, modifier = Modifier.testTag("batches_item_${index}_code_text"))
        Text(b.name, color = TextPrimary, modifier = Modifier.testTag("batches_item_${index}_name_text"))
        Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("${b.organism} • ${b.status}", color = TextMuted, style = MaterialTheme.typography.bodySmall,
                modifier = Modifier.weight(1f).testTag("batches_item_${index}_status_text"))
            StatusChip(b.status, "batches_item_${index}_status_chip")
        }
    }
}

@Composable
fun BatchDetailScreen(
    onBack: () -> Unit,
    onEdit: (Int) -> Unit,
    onDeleted: () -> Unit,
    vm: BatchDetailViewModel = hiltViewModel(),
) {
    val s by vm.state.collectAsStateWithLifecycle()
    val session by vm.session.collectAsStateWithLifecycle()
    ReloadOnResume { vm.load() }
    LivePoll { vm.load() }
    val ctx = LocalContext.current
    var confirm by remember { mutableStateOf(false) }
    val photoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        uri?.let { u -> readUri(ctx, u)?.let { (n, m, b) -> vm.uploadPhoto(n, m, b) } }
    }
    LaunchedEffect(s.deleted) { if (s.deleted) onDeleted() }

    Column(Modifier.fillMaxSize().background(NavyBackground).verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(onBack, Modifier.defaultMinSize(minHeight = 48.dp).testTag("batch_detail_back_btn")) { Text("Back", color = TealPrimary) }
        LoadState(s.loading, s.error, "batch_detail") { vm.load() }
        s.message?.let { Text(it, color = StatusSuccess, modifier = Modifier.testTag("batch_detail_message_text")) }
        val b = s.batch ?: return@Column
        Text(b.batchCode, color = TealPrimary, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("batch_detail_code_text"))
        Text(b.name, color = TextPrimary, style = MaterialTheme.typography.titleMedium, modifier = Modifier.testTag("batch_detail_name_text"))
        Text("Organism: ${b.organism}", color = TextSecondary, modifier = Modifier.testTag("batch_detail_organism_text"))
        Text("Status: ${b.status}", color = TextSecondary, modifier = Modifier.testTag("batch_detail_status_text"))
        StatusChip(b.status, "batch_detail_status_chip")
        Text("Volume: ${b.volumeLiters} L", color = TextSecondary, modifier = Modifier.testTag("batch_detail_volume_text"))
        Text("Temperature: ${b.currentTemperature} / ${b.targetTemperature} °C", color = TextSecondary, modifier = Modifier.testTag("batch_detail_temp_text"))
        Text("pH: ${b.currentPh} / ${b.targetPh}", color = TextSecondary, modifier = Modifier.testTag("batch_detail_ph_text"))
        Text("Dissolved O₂: ${b.dissolvedOxygen} %", color = TextSecondary, modifier = Modifier.testTag("batch_detail_do_text"))
        Text("Substrate: ${b.substrateConcentration} g/L  Biomass: ${b.biomassConcentration} g/L  Yield: ${b.productYield} g/L",
            color = TextSecondary, modifier = Modifier.testTag("batch_detail_metrics_text"))
        if (b.notes.isNotBlank()) Text("Notes: ${b.notes}", color = TextMuted, modifier = Modifier.testTag("batch_detail_notes_text"))
        mediaUrl(b.photo)?.let {
            AsyncImage(it, "Batch photo", Modifier.fillMaxWidth().height(180.dp).testTag("batch_detail_photo_image"))
        }
        if (session.canWrite) {
            FeroviaPrimaryButton("Edit", "batch_detail_edit_btn", { onEdit(b.id) })
            OutlinedButton({ photoPicker.launch("image/*") }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_upload_photo_btn")) {
                Text("Upload photo", color = TealPrimary)
            }
            OutlinedButton({ confirm = true }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_delete_btn")) {
                Text("Delete", color = StatusCritical)
            }
        }
    }
    if (confirm) {
        AlertDialog(
            onDismissRequest = { confirm = false },
            modifier = Modifier.testTag("batch_detail_delete_dialog"),
            title = { Text("Delete batch?") },
            text = { Text("This cannot be undone.") },
            confirmButton = { TextButton({ confirm = false; vm.delete() }, Modifier.testTag("batch_detail_delete_confirm_btn")) { Text("Delete", color = StatusCritical) } },
            dismissButton = { TextButton({ confirm = false }, Modifier.testTag("batch_detail_delete_cancel_btn")) { Text("Cancel") } },
        )
    }
}

@Composable
fun BatchFormScreen(onBack: () -> Unit, onSaved: () -> Unit, vm: BatchFormViewModel = hiltViewModel()) {
    val s by vm.state.collectAsStateWithLifecycle()
    var code by remember { mutableStateOf("") }
    var name by remember { mutableStateOf("") }
    var organism by remember { mutableStateOf("") }
    var status by remember { mutableStateOf("planned") }
    var notes by remember { mutableStateOf("") }
    val nums = remember { mutableStateMapOf<String, String>().apply { BATCH_NUM_FIELDS.forEach { put(it.key, it.default) } } }

    LaunchedEffect(s.initial) {
        s.initial?.let { b ->
            code = b.batchCode; name = b.name; organism = b.organism; status = b.status; notes = b.notes
            nums["volume"] = b.volumeLiters.toString(); nums["target_temp"] = b.targetTemperature.toString()
            nums["current_temp"] = b.currentTemperature.toString(); nums["target_ph"] = b.targetPh.toString()
            nums["current_ph"] = b.currentPh.toString(); nums["do"] = b.dissolvedOxygen.toString()
            nums["substrate"] = b.substrateConcentration.toString(); nums["biomass"] = b.biomassConcentration.toString()
            nums["yield"] = b.productYield.toString()
        }
    }
    LaunchedEffect(s.saved) { if (s.saved) onSaved() }

    Column(Modifier.fillMaxSize().background(NavyBackground).verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(if (vm.editId == null) "New batch" else "Edit batch", color = TealPrimary,
            style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("batch_form_title_text"))
        s.error?.let { FeroviaErrorBanner(it, "batch_form_error_banner") }
        FeroviaTextField(code, { code = it }, "Batch code", "batch_form_code_input")
        FeroviaTextField(name, { name = it }, "Name", "batch_form_name_input")
        FeroviaTextField(organism, { organism = it }, "Organism", "batch_form_organism_input")
        FeroviaDropdown("Status", status, FORM_STATUS_OPTIONS, "batch_form_status_dropdown", { status = it })
        BATCH_NUM_FIELDS.forEach { f ->
            FeroviaTextField(nums[f.key] ?: "", { nums[f.key] = it }, f.label, "batch_form_${f.key}_input", keyboardType = KeyboardType.Decimal)
        }
        FeroviaTextField(notes, { notes = it }, "Notes", "batch_form_notes_input", singleLine = false)
        FeroviaPrimaryButton("Save", "batch_form_save_btn", {
            when (val r = validateBatchForm(code, name, organism, status, notes, nums)) {
                is FormResult.Ok -> vm.save(r.request)
                is FormResult.Invalid -> vm.fail(r.message)
            }
        }, loading = s.loading)
        OutlinedButton(onBack, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_form_cancel_btn")) { Text("Cancel", color = TealPrimary) }
    }
}
