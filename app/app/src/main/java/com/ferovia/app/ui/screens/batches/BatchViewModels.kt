package com.ferovia.app.ui.screens.batches

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.ferovia.app.data.local.TokenDataStore
import com.ferovia.app.data.local.UserSession
import com.ferovia.app.data.remote.dto.BatchDto
import com.ferovia.app.data.remote.dto.AlertDto
import com.ferovia.app.data.remote.dto.BatchKpisDto
import com.ferovia.app.data.remote.dto.BatchRequest
import com.ferovia.app.data.remote.dto.OrganismDto
import com.ferovia.app.data.remote.dto.SampleDto
import com.ferovia.app.data.remote.dto.SampleRequest
import com.ferovia.app.data.repository.ApiResult
import com.ferovia.app.data.repository.FeroviaRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import javax.inject.Inject

val BATCH_STATUSES = listOf("planned", "active", "paused", "completed", "aborted")

data class BatchListState(
    val loading: Boolean = true,
    val error: String? = null,
    val items: List<BatchDto> = emptyList(),
    val count: Int = 0,
    val page: Int = 1,
    val hasNext: Boolean = false,
    val search: String = "",
    val status: String = "",
    val organism: String = "",
    val dateFrom: String = "",
    val dateTo: String = "",
    val message: String? = null,
)

@HiltViewModel
class BatchListViewModel @Inject constructor(
    private val repo: FeroviaRepository,
    tokens: TokenDataStore,
) : ViewModel() {
    val session: StateFlow<UserSession> = tokens.sessionFlow
        .stateIn(viewModelScope, SharingStarted.Eagerly, UserSession())
    private val _s = MutableStateFlow(BatchListState())
    val state: StateFlow<BatchListState> = _s.asStateFlow()
    private var job: Job? = null


    fun load(page: Int = _s.value.page) {
        job?.cancel()
        job = viewModelScope.launch {
            val c = _s.value
            _s.update { it.copy(loading = true, error = null, page = page) }
            when (val r = repo.batches(page, c.search, c.status, c.organism, c.dateFrom, c.dateTo)) {
                is ApiResult.Success -> _s.update {
                    it.copy(loading = false, items = r.data.results, count = r.data.count, hasNext = r.data.next != null)
                }
                is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message, items = emptyList()) }
            }
        }
    }

    fun setSearch(v: String) { _s.update { it.copy(search = v) }; load(1) }
    fun setStatus(v: String) { _s.update { it.copy(status = v) }; load(1) }
    fun setOrganism(v: String) { _s.update { it.copy(organism = v) }; load(1) }
    fun setDateFrom(v: String) { _s.update { it.copy(dateFrom = v) }; load(1) }
    fun setDateTo(v: String) { _s.update { it.copy(dateTo = v) }; load(1) }
    fun clearFilters() { _s.update { it.copy(search = "", status = "", organism = "", dateFrom = "", dateTo = "") }; load(1) }
    fun nextPage() { if (_s.value.hasNext) load(_s.value.page + 1) }
    fun prevPage() { if (_s.value.page > 1) load(_s.value.page - 1) }

    fun importCsv(name: String, bytes: ByteArray) = viewModelScope.launch {
        when (val r = repo.importCsv(name, bytes)) {
            is ApiResult.Success -> { _s.update { it.copy(message = "Imported ${r.data.createdCount} batches.") }; load(1) }
            is ApiResult.Error -> _s.update { it.copy(message = null, error = r.message) }
        }
    }.let { }
}

data class BatchDetailState(
    val loading: Boolean = true,
    val error: String? = null,
    val batch: BatchDto? = null,
    val message: String? = null,
    val deleted: Boolean = false,
    val samples: List<SampleDto> = emptyList(),
    val kpis: BatchKpisDto? = null,
    val openAlerts: List<AlertDto> = emptyList(),
    val sampleError: String? = null,
    val sampleSaving: Boolean = false,
    val sampleAdded: Int = 0,
    val readingCount: Int = 0,
    val readingError: String? = null,
    val readingSaving: Boolean = false,
    val readingAdded: Int = 0,
    val reportMessage: String? = null,
    val reportError: String? = null,
    val reportBusy: Boolean = false,
)

@HiltViewModel
class BatchDetailViewModel @Inject constructor(
    private val repo: FeroviaRepository,
    handle: SavedStateHandle,
    private val tokenStore: TokenDataStore,
    private val http: okhttp3.OkHttpClient,
) : ViewModel() {
    private val id: Int = handle.get<Int>("id") ?: 0
    private val tokens = tokenStore
    val session: StateFlow<UserSession> = tokens.sessionFlow
        .stateIn(viewModelScope, SharingStarted.Eagerly, UserSession())
    private val _s = MutableStateFlow(BatchDetailState())
    val state: StateFlow<BatchDetailState> = _s.asStateFlow()


    fun load() { viewModelScope.launch {
        _s.update { it.copy(loading = true, error = null) }
        when (val r = repo.batch(id)) {
            is ApiResult.Success -> _s.update { it.copy(loading = false, batch = r.data) }
            is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message) }
        }
        loadScience()
    } }

    /** Samples, KPIs and open alerts; failures here never hide the batch itself. */
    private suspend fun loadScience() {
        (repo.samples(id) as? ApiResult.Success)?.let { r -> _s.update { it.copy(samples = r.data.results) } }
        (repo.batchKpis(id) as? ApiResult.Success)?.let { r -> _s.update { it.copy(kpis = r.data.kpis) } }
        (repo.batchAlerts(id) as? ApiResult.Success)?.let { r -> _s.update { it.copy(openAlerts = r.data.results) } }
        (repo.readings(id) as? ApiResult.Success)?.let { r -> _s.update { it.copy(readingCount = r.data.count) } }
    }

    fun verifySample(sid: Int) { viewModelScope.launch {
        _s.update { it.copy(sampleError = null) }
        when (val r = repo.verifySample(id, sid)) {
            is ApiResult.Success -> load()
            is ApiResult.Error -> _s.update { it.copy(sampleError = r.message) }
        }
    } }

    fun addReading(req: com.ferovia.app.data.remote.dto.ReadingRequest) { saveReadings { repo.addReading(id, req) } }
    fun importReadings(name: String, bytes: ByteArray) { saveReadings { repo.importReadingsCsv(id, name, bytes) } }
    fun readingFail(message: String) = _s.update { it.copy(readingError = message) }

    private fun saveReadings(request: suspend () -> ApiResult<Unit>) { viewModelScope.launch {
        _s.update { it.copy(readingSaving = true, readingError = null) }
        when (val r = request()) {
            is ApiResult.Success -> { _s.update { it.copy(readingSaving = false, readingAdded = it.readingAdded + 1) }; load() }
            is ApiResult.Error -> _s.update { it.copy(readingSaving = false, readingError = r.message) }
        }
    } }

    /**
     * Generates the report through the app's authenticated OkHttp client (JWT interceptor + refresh authenticator, 75 s read timeout
     * for the ~23 s generation), saves it to Downloads as Ferovia_<code>_report.pdf and opens it. [open] runs on the main thread.
     */
    fun downloadReport(ctx: android.content.Context, apiBase: String, batchCode: String, open: (android.net.Uri) -> Boolean) {
        if (_s.value.reportBusy) return
        viewModelScope.launch {
            _s.update { it.copy(reportMessage = null, reportError = null, reportBusy = true) }
            // A cheap authenticated call first: a 401 here refreshes the token before the long download.
            (repo.batch(id) as? ApiResult.Error)?.let { e -> _s.update { it.copy(reportBusy = false, reportError = e.message) }; return@launch }
            val name = reportFileName(batchCode)
            val outcome: Pair<android.net.Uri?, String?> = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                try {
                    http.newCall(buildReportRequest(reportUrl(apiBase, id), tokenStore.currentSession().accessToken)).execute().use { resp ->
                        val body = resp.body
                        when {
                            !resp.isSuccessful -> null to "Report failed (HTTP ${resp.code}). Please try again."
                            body == null -> null to "The server sent an empty report."
                            !(resp.header("Content-Type") ?: "").lowercase().startsWith("application/pdf") -> null to "The server did not return a PDF (${resp.header("Content-Type") ?: "no content type"})."
                            else -> savePdfToDownloads(ctx, name, body.byteStream()).let { u -> if (u == null) null to "Could not save the report to Downloads." else u to null }
                        }
                    }
                } catch (e: Exception) { null to "Report download failed: ${e.message ?: "network error"}" }
            }
            val (uri, err) = outcome
            if (uri == null) { _s.update { it.copy(reportBusy = false, reportError = err) }; return@launch }
            val opened = open(uri)
            _s.update { it.copy(reportBusy = false, reportMessage = if (opened) "Saved to Downloads as $name and opened." else "Saved to Downloads. Install a PDF viewer to open it.") }
        }
    }

    fun addSample(req: SampleRequest) { viewModelScope.launch {
        _s.update { it.copy(sampleSaving = true, sampleError = null) }
        when (val r = repo.addSample(id, req)) {
            is ApiResult.Success -> { _s.update { it.copy(sampleSaving = false, sampleAdded = it.sampleAdded + 1) }; load() }
            is ApiResult.Error -> _s.update { it.copy(sampleSaving = false, sampleError = r.message) }
        }
    } }

    fun updateSample(sid: Int, req: SampleRequest) { viewModelScope.launch {
        _s.update { it.copy(sampleSaving = true, sampleError = null) }
        when (val r = repo.updateSample(id, sid, sampleEditJson(req))) {
            is ApiResult.Success -> { _s.update { it.copy(sampleSaving = false, sampleAdded = it.sampleAdded + 1) }; load() }
            is ApiResult.Error -> _s.update { it.copy(sampleSaving = false, sampleError = r.message) }
        }
    } }

    fun deleteSample(sid: Int) { viewModelScope.launch {
        _s.update { it.copy(sampleError = null) }
        when (val r = repo.deleteSample(id, sid)) {
            is ApiResult.Success -> load()
            is ApiResult.Error -> _s.update { it.copy(sampleError = r.message) }
        }
    } }

    fun sampleFail(message: String) = _s.update { it.copy(sampleError = message) }

    /** Start/pause/abort (batch.operate), complete (batch.complete) or reopen (batch.reopen); the server checks the same permission. */
    fun setStatus(status: String) { viewModelScope.launch {
        when (val r = repo.setBatchStatus(id, status)) {
            is ApiResult.Success -> load()
            is ApiResult.Error -> _s.update { it.copy(error = r.message) }
        }
    } }

    fun delete() { viewModelScope.launch {
        when (val r = repo.deleteBatch(id)) {
            is ApiResult.Success -> _s.update { it.copy(deleted = true) }
            is ApiResult.Error -> _s.update { it.copy(error = r.message) }
        }
    } }

    fun uploadPhoto(name: String, mime: String, bytes: ByteArray) { viewModelScope.launch {
        _s.update { it.copy(message = null, error = null) }
        when (val r = repo.uploadPhoto(id, name, mime, bytes)) {
            is ApiResult.Success -> { _s.update { it.copy(message = "Photo uploaded.") }; load() }
            is ApiResult.Error -> _s.update { it.copy(error = r.message) }
        }
    } }
}

data class BatchFormState(
    val loading: Boolean = false,
    val error: String? = null,
    val saved: Boolean = false,
    val initial: BatchDto? = null,
    val organisms: List<OrganismDto> = emptyList(),
)

@HiltViewModel
class BatchFormViewModel @Inject constructor(
    private val repo: FeroviaRepository,
    handle: SavedStateHandle,
    tokenStore: TokenDataStore,
) : ViewModel() {
    val session: StateFlow<UserSession> = tokenStore.sessionFlow.stateIn(viewModelScope, SharingStarted.Eagerly, UserSession())
    val editId: Int? = handle.get<Int>("id")?.takeIf { it > 0 }
    private val _s = MutableStateFlow(BatchFormState(loading = editId != null))
    val state: StateFlow<BatchFormState> = _s.asStateFlow()

    init {
        viewModelScope.launch {
            (repo.organisms() as? ApiResult.Success)?.let { r -> _s.update { it.copy(organisms = r.data.results) } }
        }
        editId?.let { id -> viewModelScope.launch {
            when (val r = repo.batch(id)) {
                is ApiResult.Success -> _s.update { it.copy(loading = false, initial = r.data) }
                is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message) }
            }
        } }
    }

    fun save(req: BatchRequest) { viewModelScope.launch {
        _s.update { it.copy(loading = true, error = null) }
        val r = if (editId == null) repo.createBatch(req) else repo.updateBatch(editId, req)
        when (r) {
            is ApiResult.Success -> _s.update { it.copy(loading = false, saved = true) }
            is ApiResult.Error -> _s.update { it.copy(loading = false, error = r.message) }
        }
    } }

    fun fail(message: String) = _s.update { it.copy(error = message) }
}
