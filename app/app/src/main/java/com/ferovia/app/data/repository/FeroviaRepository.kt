package com.ferovia.app.data.repository

import com.ferovia.app.data.remote.FeroviaApiService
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
) {
    private val _unread = MutableStateFlow(0)
    val unreadCount: StateFlow<Int> = _unread.asStateFlow()

    private suspend fun <T> call(fallback: String, block: suspend () -> Response<T>): ApiResult<T> =
        try {
            val resp = block()
            val body = resp.body()
            if (resp.isSuccessful && body != null) ApiResult.Success(body)
            else ApiResult.Error(AuthRepository.parseError(resp, fallback), resp.code())
        } catch (e: IOException) {
            ApiResult.Error("Network unavailable. Check your connection and retry.")
        } catch (e: Exception) {
            ApiResult.Error(e.localizedMessage ?: fallback)
        }

    suspend fun dashboard() = call("Failed to load dashboard.") { api.dashboard() }

    suspend fun batches(
        page: Int, search: String, status: String, organism: String, dateFrom: String, dateTo: String,
    ) = call("Failed to load batches.") {
        api.listBatches(
            page,
            search.trim().ifEmpty { null },
            status.ifEmpty { null },
            organism.trim().ifEmpty { null },
            dateFrom.trim().ifEmpty { null },
            dateTo.trim().ifEmpty { null },
        )
    }

    suspend fun batch(id: Int) = call("Failed to load batch.") { api.getBatch(id) }
    suspend fun createBatch(b: BatchRequest) = call("Failed to create batch.") { api.createBatch(b) }
    suspend fun updateBatch(id: Int, b: BatchRequest) = call("Failed to update batch.") { api.updateBatch(id, b) }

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

    suspend fun simulate(r: SimulateRequest) = call("Simulation failed.") { api.simulate(r) }
    suspend fun afie(r: AfieEvaluateRequest) = call("AFIE evaluation failed.") { api.afieEvaluate(r) }
    suspend fun ai(r: AiRecommendRequest) = call("AI recommendation failed.") { api.aiRecommend(r) }

    suspend fun alerts(severity: String) = call("Failed to load alerts.") {
        api.alerts(severity.ifEmpty { null })
    }.also { if (it is ApiResult.Success && severity.isEmpty()) _unread.value = it.data.results.count { a -> !a.isRead } }

    suspend fun refreshUnread() {
        val r = call("") { api.unreadCount() }
        if (r is ApiResult.Success) _unread.value = r.data.unreadCount
    }

    suspend fun markRead(id: Int) = call("Could not mark alert as read.") { api.markRead(id) }
        .also { refreshUnread() }

    fun clearUnread() { _unread.value = 0 }
}
