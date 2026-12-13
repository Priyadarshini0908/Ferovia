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
import com.ferovia.app.data.remote.dto.SampleDto
import com.ferovia.app.ui.components.*
import com.ferovia.app.ui.theme.*

private val STATUS_OPTIONS = listOf("" to "All") + BATCH_STATUSES.map { it to it.replaceFirstChar(Char::uppercase) }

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
            if (com.ferovia.app.ui.RolePolicy.canCreateBatch(session.permissions)) {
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
    var confirmAbort by remember { mutableStateOf(false) }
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
        Text("Substrate: ${b.substrateName.ifBlank { "–" }} · S0 ${b.s0?.let { "$it g/L" } ?: "–"} · X0 ${b.x0?.let { "$it g/L" } ?: "–"} · mode: ${b.mode ?: "–"}", color = TextSecondary,
            modifier = Modifier.testTag("batch_detail_science_text"))
        if (b.notes.isNotBlank()) Text("Notes: ${b.notes}", color = TextMuted, modifier = Modifier.testTag("batch_detail_notes_text"))
        mediaUrl(b.photo)?.let {
            AsyncImage(it, "Batch photo", Modifier.fillMaxWidth().height(180.dp).testTag("batch_detail_photo_image"))
        }
        s.reportMessage?.let { Text(it, color = StatusSuccess, modifier = Modifier.testTag("batch_detail_report_message_text")) }
        s.reportError?.let { FeroviaErrorBanner(it, "batch_detail_report_error_banner") }
        if (com.ferovia.app.ui.RolePolicy.canDownloadReport(session.permissions)) {
            if (s.reportBusy) Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                androidx.compose.material3.CircularProgressIndicator(Modifier.size(22.dp).testTag("batch_detail_report_progress"), color = TealPrimary, strokeWidth = 2.dp)
                Text("  Generating report (this can take up to a minute)…", color = TextSecondary, modifier = Modifier.testTag("batch_detail_report_progress_text"))
            }
            OutlinedButton({
                vm.downloadReport(ctx, BuildConfig.API_BASE_URL, b.batchCode) { uri -> openPdf(ctx, uri) }
            }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_report_btn"), enabled = !s.reportBusy) {
                Text("Download report (PDF)", color = TealPrimary)
            }
        }
        val p = session.permissions
        if (com.ferovia.app.ui.RolePolicy.canStart(p, b.status)) {
            FeroviaPrimaryButton(if (b.status.equals("paused", true)) "Resume" else "Start", "batch_detail_start_btn", { vm.setStatus("active") })
        }
        if (com.ferovia.app.ui.RolePolicy.canPause(p, b.status)) {
            OutlinedButton({ vm.setStatus("paused") }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_pause_btn")) {
                Text("Pause", color = TealPrimary)
            }
        }
        if (com.ferovia.app.ui.RolePolicy.canAbort(p, b.status)) {
            OutlinedButton({ confirmAbort = true }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_abort_btn")) {
                Text("Abort", color = StatusCritical)
            }
        }
        if (com.ferovia.app.ui.RolePolicy.canAddReadings(p, b.status)) ReadingsSection(s, vm)
        BatchScienceSection(b, s, p, vm)
        if (com.ferovia.app.ui.RolePolicy.canEditBatch(p)) FeroviaPrimaryButton("Edit", "batch_detail_edit_btn", { onEdit(b.id) })
        if (com.ferovia.app.ui.RolePolicy.canUploadPhoto(p)) {
            OutlinedButton({ photoPicker.launch("image/*") }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_upload_photo_btn")) {
                Text("Upload photo", color = TealPrimary)
            }
        }
        if (com.ferovia.app.ui.RolePolicy.canComplete(p, b.status)) {
            OutlinedButton({ vm.setStatus("completed") }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_complete_btn")) {
                Text("Mark completed", color = TealPrimary)
            }
        }
        if (com.ferovia.app.ui.RolePolicy.canReopen(p, b.status)) {
            OutlinedButton({ vm.setStatus("active") }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_reopen_btn")) {
                Text("Reopen batch", color = TealPrimary)
            }
        }
        if (com.ferovia.app.ui.RolePolicy.canDeleteBatch(p)) {
            OutlinedButton({ confirm = true }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_delete_btn")) {
                Text("Delete", color = StatusCritical)
            }
        }
    }
    if (confirmAbort) {
        AlertDialog(
            onDismissRequest = { confirmAbort = false },
            modifier = Modifier.exposeTestTags().testTag("batch_detail_abort_dialog"),
            title = { Text("Abort batch?") },
            text = { Text("The batch is marked as aborted.") },
            confirmButton = { TextButton({ confirmAbort = false; vm.setStatus("aborted") }, Modifier.testTag("batch_detail_abort_confirm_btn")) { Text("Abort batch", color = StatusCritical) } },
            dismissButton = { TextButton({ confirmAbort = false }, Modifier.testTag("batch_detail_abort_cancel_btn")) { Text("Cancel") } },
        )
    }
    if (confirm) {
        AlertDialog(
            onDismissRequest = { confirm = false },
            modifier = Modifier.exposeTestTags().testTag("batch_detail_delete_dialog"),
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
    val me by vm.session.collectAsStateWithLifecycle()
    var code by remember { mutableStateOf("") }
    var name by remember { mutableStateOf("") }
    var organism by remember { mutableStateOf("") }
    var status by remember { mutableStateOf("planned") }
    var notes by remember { mutableStateOf("") }
    val nums = remember { mutableStateMapOf<String, String>().apply { (BATCH_NUM_FIELDS + BATCH_SCI_FIELDS).forEach { put(it.key, it.default) } } }
    var substrateName by remember { mutableStateOf("") }
    var mode by remember { mutableStateOf("batch") }
    var organismRef by remember { mutableStateOf<Int?>(null) }

    LaunchedEffect(s.initial) {
        s.initial?.let { b ->
            code = b.batchCode; name = b.name; organism = b.organism; status = b.status; notes = b.notes
            nums["volume"] = b.volumeLiters.toString(); nums["target_temp"] = b.targetTemperature.toString()
            nums["current_temp"] = b.currentTemperature.toString(); nums["target_ph"] = b.targetPh.toString()
            nums["current_ph"] = b.currentPh.toString(); nums["do"] = b.dissolvedOxygen.toString()
            nums["substrate"] = b.substrateConcentration.toString(); nums["biomass"] = b.biomassConcentration.toString()
            nums["yield"] = b.productYield.toString()
            b.s0?.let { nums["s0"] = it.toString() }; b.x0?.let { nums["x0"] = it.toString() }
            substrateName = b.substrateName; mode = b.mode ?: "batch"; organismRef = b.organismRef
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
        val picked = s.organisms.firstOrNull { it.id == organismRef }
        FeroviaDropdown("Organism preset", organismRef?.toString() ?: "", listOf("" to "Custom (type below)") + s.organisms.map { it.id.toString() to it.name },
            "batch_form_organism_dropdown", onSelect = { v ->
                organismRef = v.toIntOrNull()
                s.organisms.firstOrNull { it.id == organismRef }?.let { o ->
                    organism = o.name; nums["target_temp"] = o.tOpt.toString(); nums["target_ph"] = o.phOpt.toString()
                    if (vm.editId == null) {
                        nums["current_temp"] = o.tOpt.toString(); nums["current_ph"] = o.phOpt.toString()
                        if (o.doAlerts) nums["do"] = maxOf(o.doMin + 15, 45.0).toString()
                    }
                }
            })
        LegendText(
            picked?.let { o ->
                "${o.name} ranges: temperature ${o.tMin}–${o.tMax} °C (optimum ${o.tOpt} °C); pH ${o.phMin}–${o.phMax} (optimum ${o.phOpt}); " +
                    (if (o.doAlerts) "dissolved oxygen ≥ ${o.doMin} %" else "dissolved-oxygen alerts off for this organism") +
                    (if (o.productName.isNotBlank()) "; product: ${o.productName}" else "") + ". Typical values, edit for your strain."
            } ?: "Choose an organism to fill the default setpoints and see its ranges.",
            tag = "batch_form_ranges_text",
        )
        FeroviaTextField(organism, { organism = it; organismRef = null }, "Organism (name)", "batch_form_organism_input")
        FeroviaDropdown("Status", status, com.ferovia.app.ui.RolePolicy.formStatuses(BATCH_STATUSES, me.permissions, s.initial?.status ?: "")
            .map { it to it.replaceFirstChar(Char::uppercase) }, "batch_form_status_dropdown", { status = it })
        FeroviaTextField(substrateName, { substrateName = it }, "Substrate (name, e.g. glucose)", "batch_form_substrate_name_input")
        FeroviaDropdown("Mode (only batch is modelled)", mode, BATCH_MODES, "batch_form_mode_dropdown", { mode = it })
        val locked = if (vm.editId == null) emptySet() else com.ferovia.app.ui.RolePolicy.lockedFields(me.permissions)
        BATCH_NUM_FIELDS.filter { it.key !in locked }.forEach { f ->
            FeroviaTextField(nums[f.key] ?: "", { nums[f.key] = it }, f.label, "batch_form_${f.key}_input", keyboardType = KeyboardType.Decimal)
        }
        BATCH_SCI_FIELDS.forEach { f ->
            FeroviaTextField(nums[f.key] ?: "", { nums[f.key] = it }, f.label, "batch_form_${f.key}_input", keyboardType = KeyboardType.Decimal)
        }
        FeroviaTextField(notes, { notes = it }, "Notes", "batch_form_notes_input", singleLine = false)
        FeroviaPrimaryButton("Save", "batch_form_save_btn", {
            when (val r = validateBatchForm(code, name, organism, status, notes, nums, substrateName, mode, organismRef)) {
                is FormResult.Ok -> vm.save(r.request)
                is FormResult.Invalid -> vm.fail(r.message)
            }
        }, loading = s.loading)
        OutlinedButton(onBack, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_form_cancel_btn")) { Text("Cancel", color = TealPrimary) }
    }
}

private val PHASE_LABEL = mapOf("lag" to "Lag", "exponential" to "Exponential", "deceleration" to "Deceleration", "stationary" to "Stationary", "death" to "Death")

private fun f3(v: Double?, nd: Int = 3) = if (v == null) "–" else "%.${nd}f".format(v)

/** Phase, KPI panel (with units and the "check data" flag), samples table + add form, and open alerts of one batch. */
@Composable
private fun BatchScienceSection(b: BatchDto, s: BatchDetailState, perms: Set<String>, vm: BatchDetailViewModel) {
    val canWriteRole = com.ferovia.app.ui.RolePolicy.SAMPLE_MANAGE in perms
    val canDelete = com.ferovia.app.ui.RolePolicy.canDeleteSamples(perms, b.status)
    val canVerify = com.ferovia.app.ui.RolePolicy.canVerifySamples(perms)
    val locked = b.status.equals("completed", ignoreCase = true)   // completed batches: samples locked until reopened
    val canWrite = canWriteRole && !locked
    val k = s.kpis
    SectionTitle("Current phase", "batch_detail_phase_title_text")
    Text(PHASE_LABEL[b.phase] ?: (b.phase ?: "Not determined (needs ≥ 3 biomass samples)"), color = SkySecondary,
        modifier = Modifier.testTag("batch_detail_phase_text"))

    SectionTitle("Yield KPIs" + if (k?.frozen == true) " (frozen at completion)" else "", "batch_detail_kpi_title_text")
    if (k != null) {
        if (k.checkData) FeroviaErrorBanner("Check data: " + k.checkDataReasons.joinToString("; ").ifBlank { "Yp/s exceeds the theoretical maximum, so the data are suspect." }, "batch_detail_check_data_text")
        val cards = listOf(
            Triple("Titre (g/L)", f3(k.titre), "titre"), Triple("Yp/s (g/g)", f3(k.ypS), "yp_s"),
            Triple("% of theoretical yield (%)", f3(k.pctOfTheoretical, 1), "pct_of_theoretical"),
            Triple("Yx/s (g/g)", f3(k.yxS) + if (k.biomassEstimated && k.yxS != null) " est." else "", "yx_s"),
            Triple("Productivity (g/L/h)", f3(k.productivity), "productivity"),
            Triple("Substrate conversion (%)", f3(k.conversionPct, 1), "substrate_conversion_pct"),
            Triple("Max observed μ (1/h)", f3(k.maxMuObs), "max_mu_obs"), Triple("Doubling time (h)", f3(k.doublingTimeH, 2), "doubling_time_h"),
        )
        Column(Modifier.testTag("batch_detail_kpi_panel"), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            cards.chunked(2).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    row.forEach { (label, value, key) -> KpiCard(label, value, "batch_detail_kpi_${key}_card", Modifier.weight(1f), TealPrimary) }
                }
            }
        }
        LegendText("${k.samples} complete sample(s)" + (k.theoreticalYps?.let { "; theoretical Yp/s $it g/g" } ?: "; no simple theoretical yield for this organism") +
            (if (k.biomassEstimated) "; Yx/s uses biomass estimated from OD600" else ""), tag = "batch_detail_kpi_note_text")
    }

    SectionTitle("Samples", "batch_detail_samples_title_text")
    var editing by remember { mutableStateOf<SampleDto?>(null) }
    var confirmDelete by remember { mutableStateOf<Int?>(null) }
    val vals = remember { mutableStateMapOf<String, String>() }
    if (s.samples.isEmpty()) LegendText("No samples yet.", tag = "batch_detail_samples_empty_text")
    else Column(Modifier.fillMaxWidth().testTag("batch_detail_samples_table")) {
        Row(Modifier.fillMaxWidth()) {
            listOf("t (h)", "X (g/L)", "S (g/L)", "P (g/L)").forEach { Text(it, Modifier.weight(1f), color = TextMuted, style = MaterialTheme.typography.labelMedium) }
        }
        s.samples.forEachIndexed { i, r ->
            Row(Modifier.fillMaxWidth().testTag("batch_detail_sample_${i}_row")) {
                Text(f3(r.timeH, 2), Modifier.weight(1f), color = TextPrimary)
                Text(f3(r.biomassValue) + if (r.biomassEstimated) " est." else "", Modifier.weight(1f), color = TextPrimary)
                Text(f3(r.substrateGL), Modifier.weight(1f), color = TextPrimary)
                Text(f3(r.productGL), Modifier.weight(1f), color = TextPrimary)
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                if (r.qcVerified) Text("✔ QC verified", color = StatusSuccess, modifier = Modifier.weight(1f).testTag("batch_detail_sample_${i}_verified_badge"))
                else Spacer(Modifier.weight(1f))
                if (canVerify && !r.qcVerified) TextButton({ vm.verifySample(r.id) }, Modifier.testTag("batch_detail_sample_${i}_verify_btn")) { Text("Verify", color = TealPrimary) }
                if (canWrite) TextButton({ editing = r; vals.clear(); SAMPLE_FIELDS.forEach { f -> sampleValue(r, f.key)?.let { vals[f.key] = it.toString() } } },
                    Modifier.testTag("batch_detail_sample_${i}_edit_btn")) { Text("Edit", color = TealPrimary) }
                if (canDelete) TextButton({ if (confirmDelete == r.id) { confirmDelete = null; vm.deleteSample(r.id) } else confirmDelete = r.id },
                    Modifier.testTag("batch_detail_sample_${i}_delete_btn")) { Text(if (confirmDelete == r.id) "Really delete?" else "Delete", color = StatusCritical) }
            }
        }
        if (s.samples.any { it.biomassEstimated }) LegendText("est. = estimated from OD600 × gDCW/OD of the organism", tag = "batch_detail_samples_note_text")
    }
    if (canWriteRole && locked) LegendText("Reopen the batch to change samples.", tag = "batch_detail_samples_locked_text")
    if (canWrite) {
        LaunchedEffect(s.sampleAdded) { vals.clear(); editing = null }
        Column(Modifier.fillMaxWidth().testTag("batch_detail_sample_form"), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(editing?.let { "Edit sample at ${f3(it.timeH, 2)} h" } ?: "Add sample", color = TextPrimary, style = MaterialTheme.typography.titleSmall,
                modifier = Modifier.testTag("batch_detail_sample_form_title_text"))
            SAMPLE_FIELDS.forEach { f ->
                FeroviaTextField(vals[f.key] ?: "", { vals[f.key] = it }, f.label, "batch_detail_sample_${f.key}_input", keyboardType = KeyboardType.Decimal)
            }
            LegendText("If only OD600 is given, biomass is stored as OD600 × gDCW/OD of the organism and shown as “estimated”.", tag = "batch_detail_sample_note_text")
            s.sampleError?.let { FeroviaErrorBanner(it, "batch_detail_sample_error_banner") }
            FeroviaPrimaryButton(if (editing != null) "Save sample" else "Add sample", "batch_detail_sample_add_btn", {
                when (val r = validateSample(vals)) {
                    is SampleResult.Ok -> editing?.let { vm.updateSample(it.id, r.request) } ?: vm.addSample(r.request)
                    is SampleResult.Invalid -> vm.sampleFail(r.message)
                }
            }, loading = s.sampleSaving)
            if (editing != null) OutlinedButton({ editing = null; vals.clear() }, Modifier.fillMaxWidth().testTag("batch_detail_sample_cancel_btn")) { Text("Cancel edit", color = TealPrimary) }
        }
    }

    SectionTitle("Open alerts", "batch_detail_alerts_title_text")
    if (s.openAlerts.isEmpty()) LegendText("No open alerts.", tag = "batch_detail_alerts_empty_text")
    else Column(Modifier.testTag("batch_detail_alerts_list"), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        s.openAlerts.forEach { a ->
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(NavySurface).padding(12.dp).testTag("batch_detail_alert_${a.id}_card")) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                    SeverityChip(a.severity, "batch_detail_alert_${a.id}_severity_text")
                    Text("seen ${a.occurrences}×", color = TextMuted, modifier = Modifier.testTag("batch_detail_alert_${a.id}_count_text"))
                }
                Text(a.title, color = TextPrimary)
                Text(a.message, color = TextSecondary, style = MaterialTheme.typography.bodySmall)
                Text("Last seen: ${a.lastSeenAt?.replace('T', ' ')?.take(16) ?: "–"}" + (a.lastTimeH?.let { " (t = ${f3(it, 1)} h)" } ?: ""),
                    color = TextMuted, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("batch_detail_alert_${a.id}_lastseen_text"))
            }
        }
    }
}


/** Current value of one sample form field, used to fill the form when editing. */
fun sampleValue(r: SampleDto, key: String): Double? = when (key) {
    "time_h" -> r.timeH; "biomass_g_l" -> r.biomassGL; "od600" -> r.od600; "substrate_g_l" -> r.substrateGL; "product_g_l" -> r.productGL; else -> null
}

private val READING_FIELDS = listOf("time_h" to "Time (h)", "temperature_c" to "Temperature (°C)", "ph" to "pH", "do_pct" to "Dissolved oxygen (%)")

/** Probe readings (temperature, pH, DO), typed in or imported from CSV by whoever runs the batch. */
@Composable
private fun ReadingsSection(s: BatchDetailState, vm: BatchDetailViewModel) {
    val ctx = LocalContext.current
    val vals = remember { mutableStateMapOf<String, String>() }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        uri?.let { u -> readUri(ctx, u)?.let { (n, _, b) -> vm.importReadings(n, b) } }
    }
    LaunchedEffect(s.readingAdded) { vals.clear() }
    SectionTitle("Readings", "batch_detail_readings_title_text")
    LegendText("${s.readingCount} reading(s) recorded", tag = "batch_detail_readings_count_text")
    Column(Modifier.fillMaxWidth().testTag("batch_detail_reading_form"), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        READING_FIELDS.forEach { (key, label) ->
            FeroviaTextField(vals[key] ?: "", { vals[key] = it }, label, "batch_detail_reading_${key}_input", keyboardType = KeyboardType.Decimal)
        }
        s.readingError?.let { FeroviaErrorBanner(it, "batch_detail_reading_error_banner") }
        FeroviaPrimaryButton("Add reading", "batch_detail_reading_add_btn", {
            when (val r = validateReading(vals)) {
                is ReadingResult.Ok -> vm.addReading(r.request)
                is ReadingResult.Invalid -> vm.readingFail(r.message)
            }
        }, loading = s.readingSaving)
        OutlinedButton({ picker.launch("text/*") }, Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp).testTag("batch_detail_reading_import_btn")) { Text("Import CSV", color = TealPrimary) }
    }
}

sealed interface ReadingResult {
    data class Ok(val request: com.ferovia.app.data.remote.dto.ReadingRequest) : ReadingResult
    data class Invalid(val message: String) : ReadingResult
}

/** Same ranges as the server. */
fun validateReading(values: Map<String, String>): ReadingResult {
    val ranges = mapOf("time_h" to 0.0..5000.0, "temperature_c" to -10.0..120.0, "ph" to 0.0..14.0, "do_pct" to 0.0..100.0)
    val out = mutableMapOf<String, Double>()
    for ((key, label) in READING_FIELDS) {
        val v = values[key]?.trim()?.toDoubleOrNull()
        val range = ranges.getValue(key)
        if (v == null || v !in range) return ReadingResult.Invalid("$label must be a number between ${range.start.toInt()} and ${range.endInclusive.toInt()}.")
        out[key] = v
    }
    return ReadingResult.Ok(com.ferovia.app.data.remote.dto.ReadingRequest(out.getValue("time_h"), out.getValue("temperature_c"), out.getValue("ph"), out.getValue("do_pct")))
}
