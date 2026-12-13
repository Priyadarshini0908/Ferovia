package com.ferovia.app.data.repository

import android.content.Context
import com.ferovia.app.data.remote.FeroviaApiService
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import java.lang.reflect.Type
import com.ferovia.app.data.remote.dto.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import retrofit2.Response
import java.io.IOException
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class FeroviaRepository @Inject constructor(
    private val api: FeroviaApiService,
    @ApplicationContext private val context: Context,
) {
    private val gson = Gson()
    private val _unread = MutableStateFlow(0)
    val unreadCount: StateFlow<Int> = _unread.asStateFlow()

    // ---- live-sync status shown as "Synced just now" ----
    private val _syncedAt = MutableStateFlow(0L)
    val syncedAt: StateFlow<Long> = _syncedAt.asStateFlow()
    private val _online = MutableStateFlow(true)
    val online: StateFlow<Boolean> = _online.asStateFlow()
    private val _showingCache = MutableStateFlow(false)
    val showingCache: StateFlow<Boolean> = _showingCache.asStateFlow()

    private fun markSynced() { _online.value = true; _syncedAt.value = System.currentTimeMillis() }

    private suspend fun <T> call(fallback: String, block: suspend () -> Response<T>): ApiResult<T> =
        try {
            val resp = block()
            val body = resp.body()
            if (resp.isSuccessful && body != null) { markSynced(); ApiResult.Success(body) }
            else ApiResult.Error(AuthRepository.parseError(resp, fallback), resp.code())
        } catch (e: java.net.SocketTimeoutException) {
            _online.value = false
            ApiResult.Error("The server is taking too long (the free server may be waking up, wait ~1 minute). Pull down to retry.", NETWORK)
        } catch (e: IOException) {
            _online.value = false
            ApiResult.Error("Network unavailable. Check your connection and retry.", NETWORK)
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: fallback)
        }

    // ---- offline fallback: last good response, used ONLY when the network call itself fails ----
    private fun cacheFile(key: String) = File(File(context.filesDir, "api_cache").apply { mkdirs() }, "c_" + key.hashCode() + ".json")

    private suspend fun <T> cachedCall(key: String, type: Type, fallback: String, block: suspend () -> Response<T>): ApiResult<T> {
        val r = call(fallback, block)
        return withContext(Dispatchers.IO) {
            when {
                r is ApiResult.Success -> {
                    _showingCache.value = false
                    runCatching { cacheFile(key).writeText(gson.toJson(r.data)) }
                    r
                }
                r is ApiResult.Error && r.code == NETWORK -> {
                    val f = cacheFile(key)
                    val cached: T? = if (f.exists()) runCatching { gson.fromJson<T>(f.readText(), type) }.getOrNull() else null
                    if (cached != null) { _showingCache.value = true; ApiResult.Success(cached) } else r
                }
                else -> r
            }
        }
    }

    private var lastEtag: String? = null
    private var lastToken: String? = null

    /** Cheap change check used by the 5 s poll. Returns the current sync token, or null when the server is unreachable. */
    suspend fun syncToken(): String? = try {
        val resp = api.sync(lastEtag)
        when {
            resp.code() == 304 -> { markSynced(); lastToken }
            resp.isSuccessful && resp.body() != null -> {
                markSynced(); lastEtag = resp.headers()["ETag"]; lastToken = resp.body()!!.token; lastToken
            }
            else -> null   // older server without /api/sync/, or an auth hiccup: screens still refresh on resume / pull
        }
    } catch (e: IOException) { _online.value = false; null } catch (e: Exception) { null }

    suspend fun analytics(variable: String) = cachedCall("analytics_$variable", AnalyticsDto::class.java, "Failed to load analytics.") { api.analytics(variable) }
    suspend fun glossary() = cachedCall("glossary", GlossaryDto::class.java, "Failed to load glossary.") { api.glossary() }
    suspend fun dashboard() = cachedCall("dashboard", DashboardSummaryDto::class.java, "Failed to load dashboard.") { api.dashboard() }

    suspend fun batches(
        page: Int, search: String, status: String, organism: String, dateFrom: String, dateTo: String, pageSize: Int? = null,
    ) = cachedCall("batches_${pageSize}_${page}_${search.trim()}_${status}_${organism.trim()}_${dateFrom}_${dateTo}",
        object : TypeToken<PaginatedResponse<BatchDto>>() {}.type, "Failed to load batches.") {
        api.listBatches(
            page,
            search.trim().ifEmpty { null },
            status.ifEmpty { null },
            organism.trim().ifEmpty { null },
            dateFrom.trim().ifEmpty { null },
            dateTo.trim().ifEmpty { null },
            pageSize,
        )
    }

    suspend fun organisms() = cachedCall("organisms", object : TypeToken<PaginatedResponse<OrganismDto>>() {}.type, "Failed to load organisms.") { api.organisms() }
    suspend fun updateOrganism(id: Int, body: Map<String, Any>) = call("Failed to save organism.") { api.updateOrganism(id, body) }
    suspend fun myBatches() = call("Failed to load your batches.") { api.myBatches() }
    suspend fun samples(id: Int) = call("Failed to load samples.") { api.samples(id) }
    suspend fun addSample(id: Int, b: SampleRequest) = call("Failed to add sample.") { api.addSample(id, b) }
    suspend fun verifySample(id: Int, sid: Int) = call("Failed to verify the sample.") { api.verifySample(id, sid) }
    suspend fun readings(id: Int) = call("Failed to load readings.") { api.readings(id) }
    suspend fun addReading(id: Int, r: com.ferovia.app.data.remote.dto.ReadingRequest): ApiResult<Unit> = noBody("Failed to add the reading.") { api.addReading(id, r) }
    suspend fun importReadingsCsv(id: Int, name: String, bytes: ByteArray): ApiResult<Unit> = noBody("CSV import failed.") {
        api.importReadingsCsv(id, MultipartBody.Part.createFormData("file", name, bytes.toRequestBody("text/csv".toMediaTypeOrNull())))
    }

    private suspend fun noBody(message: String, request: suspend () -> retrofit2.Response<Unit>): ApiResult<Unit> = try {
        val resp = request()
        if (resp.isSuccessful) ApiResult.Success(Unit) else ApiResult.Error(AuthRepository.parseError(resp, message), resp.code())
    } catch (e: IOException) {
        ApiResult.Error("Network unavailable. Check your connection and retry.")
    }

    suspend fun batchKpis(id: Int) = call("Failed to load KPIs.") { api.batchKpis(id) }
    suspend fun batchAlerts(id: Int) = call("Failed to load alerts.") { api.batchAlerts(id) }

    suspend fun batch(id: Int) = call("Failed to load batch.") { api.getBatch(id) }
    suspend fun createBatch(b: BatchRequest) = call("Failed to create batch.") { api.createBatch(b) }
    suspend fun updateBatch(id: Int, b: BatchRequest) = call("Failed to update batch.") { api.updateBatch(id, b) }

    suspend fun setBatchStatus(id: Int, status: String) =
        call("Failed to change the status.") { api.patchBatch(id, "{\"status\":\"$status\"}".toRequestBody("application/json".toMediaType())) }

    suspend fun updateSample(id: Int, sid: Int, json: String) =
        call("Failed to save sample.") { api.updateSample(id, sid, json.toRequestBody("application/json".toMediaType())) }

    suspend fun deleteSample(id: Int, sid: Int): ApiResult<Unit> = try {
        val resp = api.deleteSample(id, sid)
        if (resp.isSuccessful) ApiResult.Success(Unit)
        else ApiResult.Error(AuthRepository.parseError(resp, "Failed to delete sample."), resp.code())
    } catch (e: IOException) {
        ApiResult.Error("Network unavailable. Check your connection and retry.")
    }

    suspend fun deleteBatch(id: Int): ApiResult<Unit> = try {
        val resp = api.deleteBatch(id)
        if (resp.isSuccessful) ApiResult.Success(Unit)
        else ApiResult.Error(AuthRepository.parseError(resp, "Failed to delete batch."), resp.code())
    } catch (e: IOException) {
        ApiResult.Error("Network unavailable. Check your connection and retry.")
    } catch (e: Exception) {
        ApiResult.Error(e.localizedMessage ?: "Failed to delete batch.")
    }

    suspend fun uploadPhoto(id: Int, name: String, mime: String, bytes: ByteArray) =
        call("Photo upload failed.") {
            api.uploadPhoto(id, MultipartBody.Part.createFormData("photo", name, bytes.toRequestBody(mime.toMediaTypeOrNull())))
        }

    suspend fun importCsv(name: String, bytes: ByteArray) = call("CSV import failed.") {
        api.importCsv(MultipartBody.Part.createFormData("file", name, bytes.toRequestBody("text/csv".toMediaTypeOrNull())))
    }

    suspend fun simulateV2(body: Map<String, Any>) = call("Simulation failed.") { api.simulateV2(body) }
    suspend fun whatIf(body: Map<String, Any>) = call("What-if simulation failed.") { api.whatIf(body) }
    suspend fun twinPresets() = cachedCall("twin_presets", TwinPresetsDto::class.java, "Failed to load presets.") { api.twinPresets() }
    suspend fun simulate(r: SimulateRequest) = call("Simulation failed.") { api.simulate(r) }
    suspend fun afie(r: AfieEvaluateRequest) = call("AFIE evaluation failed.") { api.afieEvaluate(r) }
    suspend fun ai(r: AiRecommendRequest) = call("AI recommendation failed.") { api.aiRecommend(r) }

    suspend fun alerts(severity: String) = cachedCall("alerts_$severity", object : TypeToken<PaginatedResponse<AlertDto>>() {}.type, "Failed to load alerts.") {
        api.alerts(severity.ifEmpty { null })
    }.also { if (it is ApiResult.Success && severity.isEmpty()) _unread.value = it.data.results.count { a -> !a.isRead } }

    suspend fun refreshUnread() {
        val r = call("") { api.unreadCount() }
        if (r is ApiResult.Success) _unread.value = r.data.unreadCount
    }

    suspend fun markRead(id: Int) = call("Could not mark alert as read.") { api.markRead(id) }
        .also { refreshUnread() }

    fun clearUnread() { _unread.value = 0 }

    companion object { const val NETWORK = -1 }
}
