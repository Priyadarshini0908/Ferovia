package com.ferovia.app.data.remote

import com.ferovia.app.data.remote.dto.AdminUserUpdateRequest
import com.ferovia.app.data.remote.dto.AuthResponse
import com.ferovia.app.data.remote.dto.ChangePasswordRequest
import com.ferovia.app.data.remote.dto.DetailResponse
import com.ferovia.app.data.remote.dto.LoginRequest
import com.ferovia.app.data.remote.dto.LogoutRequest
import com.ferovia.app.data.remote.dto.PaginatedResponse
import com.ferovia.app.data.remote.dto.ProfileUpdateRequest
import com.ferovia.app.data.remote.dto.UserDto
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.PATCH
import retrofit2.http.POST
import com.ferovia.app.data.remote.dto.*
import okhttp3.MultipartBody
import retrofit2.http.DELETE
import retrofit2.http.Multipart
import retrofit2.http.PUT
import retrofit2.http.Part
import retrofit2.http.Path
import retrofit2.http.Query

interface FeroviaApiService {
    @POST("api/auth/login/")
    suspend fun login(@Body request: LoginRequest): Response<AuthResponse>

    @POST("api/auth/logout/")
    suspend fun logout(@Body request: LogoutRequest): Response<DetailResponse>

    @GET("api/auth/profile/")
    suspend fun getProfile(): Response<UserDto>

    @PATCH("api/auth/profile/")
    suspend fun updateProfile(@Body request: ProfileUpdateRequest): Response<ProfileUpdateRequest>

    @POST("api/auth/change-password/")
    suspend fun changePassword(@Body request: ChangePasswordRequest): Response<DetailResponse>

    @GET("api/auth/permissions/")
    suspend fun permissions(): Response<com.ferovia.app.data.remote.dto.PermissionListResponse>

    @GET("api/auth/designations/")
    suspend fun designations(): Response<List<com.ferovia.app.data.remote.dto.DesignationDto>>

    @POST("api/auth/designations/")
    suspend fun addDesignation(@Body body: okhttp3.RequestBody): Response<com.ferovia.app.data.remote.dto.DesignationDto>

    @PATCH("api/auth/designations/{id}/")
    suspend fun saveDesignation(@Path("id") id: Int, @Body body: okhttp3.RequestBody): Response<com.ferovia.app.data.remote.dto.DesignationDto>

    @PATCH("api/auth/users/{id}/")
    suspend fun updateUserRaw(@Path("id") userId: Int, @Body body: okhttp3.RequestBody): Response<UserDto>

    @POST("api/auth/users/")
    suspend fun createUser(@Body body: okhttp3.RequestBody): Response<UserDto>

    @POST("api/auth/users/{id}/reset-password/")
    suspend fun resetPassword(@Path("id") userId: Int): Response<UserDto>

    @GET("api/auth/users/")
    suspend fun listUsers(): Response<PaginatedResponse<UserDto>>

    @PATCH("api/auth/users/{id}/")
    suspend fun updateUser(
        @Path("id") userId: Int,
        @Body request: AdminUserUpdateRequest,
    ): Response<UserDto>

    @GET("api/sync/")
    suspend fun sync(@retrofit2.http.Header("If-None-Match") etag: String?): Response<SyncDto>

    @GET("api/dashboard/analytics/")
    suspend fun analytics(@retrofit2.http.Query("variable") variable: String): Response<AnalyticsDto>

    @GET("api/glossary/")
    suspend fun glossary(): Response<GlossaryDto>

    @GET("api/dashboard/summary/")
    suspend fun dashboard(): Response<DashboardSummaryDto>

    @GET("api/batches/")
    suspend fun listBatches(
        @Query("page") page: Int,
        @Query("search") search: String?,
        @Query("status") status: String?,
        @Query("organism") organism: String?,
        @Query("date_from") dateFrom: String?,
        @Query("date_to") dateTo: String?,
        @Query("page_size") pageSize: Int?,
    ): Response<PaginatedResponse<BatchDto>>

    @GET("api/batches/{id}/")
    suspend fun getBatch(@Path("id") id: Int): Response<BatchDto>

    @POST("api/batches/")
    suspend fun createBatch(@Body body: BatchRequest): Response<BatchDto>

    @PUT("api/batches/{id}/")
    suspend fun updateBatch(@Path("id") id: Int, @Body body: BatchRequest): Response<BatchDto>

    @PATCH("api/batches/{id}/")
    suspend fun patchBatch(@Path("id") id: Int, @Body body: okhttp3.RequestBody): Response<BatchDto>

    @DELETE("api/batches/{id}/")
    suspend fun deleteBatch(@Path("id") id: Int): Response<Unit>

    @Multipart
    @POST("api/batches/{id}/upload-photo/")
    suspend fun uploadPhoto(@Path("id") id: Int, @Part file: MultipartBody.Part): Response<PhotoUploadResponse>

    @Multipart
    @POST("api/batches/import-csv/")
    suspend fun importCsv(@Part file: MultipartBody.Part): Response<CsvImportResponse>

    @POST("api/digital-twin/v2/simulate/")
    suspend fun simulateV2(@Body body: Map<String, @JvmSuppressWildcards Any>): Response<TwinV2Dto>

    @GET("api/digital-twin/v2/presets/")
    suspend fun twinPresets(): Response<TwinPresetsDto>

    @POST("api/digital-twin/v2/whatif/")
    suspend fun whatIf(@Body body: Map<String, @JvmSuppressWildcards Any>): Response<TwinWhatIfDto>

    @POST("api/digital-twin/simulate/")
    suspend fun simulate(@Body body: SimulateRequest): Response<SimulationResponse>

    @POST("api/afie/evaluate/")
    suspend fun afieEvaluate(@Body body: AfieEvaluateRequest): Response<AfieEvaluateResponse>

    @POST("api/ai/recommend/")
    suspend fun aiRecommend(@Body body: AiRecommendRequest): Response<AiRecommendResponse>

    @GET("api/alerts/")
    suspend fun alerts(@Query("severity") severity: String?): Response<PaginatedResponse<AlertDto>>

    @GET("api/alerts/")
    suspend fun batchAlerts(@Query("batch") batch: Int, @Query("state") state: String = "open"): Response<PaginatedResponse<AlertDto>>

    @PATCH("api/organisms/{id}/")
    suspend fun updateOrganism(@Path("id") id: Int, @Body body: Map<String, @JvmSuppressWildcards Any>): Response<OrganismDto>

    @GET("api/batches/")
    suspend fun myBatches(@Query("mine") mine: Boolean = true, @Query("page_size") pageSize: Int = 5): Response<PaginatedResponse<BatchDto>>

    @GET("api/organisms/")
    suspend fun organisms(): Response<PaginatedResponse<OrganismDto>>

    @GET("api/batches/{id}/samples/")
    suspend fun samples(@Path("id") id: Int): Response<SamplesResponse>

    @POST("api/batches/{id}/samples/")
    suspend fun addSample(@Path("id") id: Int, @Body body: SampleRequest): Response<SampleDto>

    @PATCH("api/batches/{id}/samples/{sid}/")
    suspend fun updateSample(@Path("id") id: Int, @Path("sid") sid: Int, @Body body: okhttp3.RequestBody): Response<SampleDto>

    @DELETE("api/batches/{id}/samples/{sid}/")
    suspend fun deleteSample(@Path("id") id: Int, @Path("sid") sid: Int): Response<Unit>

    @POST("api/batches/{id}/samples/{sid}/verify/")
    suspend fun verifySample(@Path("id") id: Int, @Path("sid") sid: Int): Response<SampleDto>

    @GET("api/batches/{id}/readings/")
    suspend fun readings(@Path("id") id: Int): Response<ReadingsResponse>

    @POST("api/batches/{id}/readings/")
    suspend fun addReading(@Path("id") id: Int, @Body body: ReadingRequest): Response<Unit>

    @Multipart
    @POST("api/batches/{id}/readings/import-csv/")
    suspend fun importReadingsCsv(@Path("id") id: Int, @Part file: MultipartBody.Part): Response<Unit>

    @GET("api/batches/{id}/kpis/")
    suspend fun batchKpis(@Path("id") id: Int): Response<BatchKpiResponse>

    @GET("api/alerts/unread-count/")
    suspend fun unreadCount(): Response<UnreadCountResponse>

    @POST("api/alerts/{id}/mark-read/")
    suspend fun markRead(@Path("id") id: Int): Response<AlertDto>
}
