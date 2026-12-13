package com.ferovia.app.data.remote.dto

import com.google.gson.annotations.SerializedName

data class BatchDto(
    val id: Int = 0,
    @SerializedName("batch_code") val batchCode: String = "",
    val name: String = "",
    val organism: String = "",
    @SerializedName("organism_ref") val organismRef: Int? = null,
    @SerializedName("substrate_name") val substrateName: String = "",
    @SerializedName("s0_g_l") val s0: Double? = null,
    @SerializedName("x0_g_l") val x0: Double? = null,
    val mode: String? = "batch",
    val phase: String? = null,
    val status: String = "planned",
    @SerializedName("volume_liters") val volumeLiters: Double = 0.0,
    @SerializedName("target_temperature") val targetTemperature: Double = 0.0,
    @SerializedName("current_temperature") val currentTemperature: Double = 0.0,
    @SerializedName("target_ph") val targetPh: Double = 0.0,
    @SerializedName("current_ph") val currentPh: Double = 0.0,
    @SerializedName("dissolved_oxygen") val dissolvedOxygen: Double = 0.0,
    @SerializedName("substrate_concentration") val substrateConcentration: Double = 0.0,
    @SerializedName("biomass_concentration") val biomassConcentration: Double = 0.0,
    @SerializedName("product_yield") val productYield: Double = 0.0,
    val notes: String = "",
    val photo: String? = null,
    @SerializedName("created_by_email") val createdByEmail: String? = null,
)

data class BatchRequest(
    @SerializedName("batch_code") val batchCode: String,
    val name: String,
    val organism: String,
    val status: String,
    @SerializedName("volume_liters") val volumeLiters: Double,
    @SerializedName("target_temperature") val targetTemperature: Double,
    @SerializedName("current_temperature") val currentTemperature: Double,
    @SerializedName("target_ph") val targetPh: Double,
    @SerializedName("current_ph") val currentPh: Double,
    @SerializedName("dissolved_oxygen") val dissolvedOxygen: Double,
    @SerializedName("substrate_concentration") val substrateConcentration: Double,
    @SerializedName("biomass_concentration") val biomassConcentration: Double,
    @SerializedName("product_yield") val productYield: Double,
    val notes: String,
    // null = not sent (the backend keeps / derives its default)
    @SerializedName("organism_ref") val organismRef: Int? = null,
    @SerializedName("substrate_name") val substrateName: String? = null,
    @SerializedName("s0_g_l") val s0: Double? = null,
    @SerializedName("x0_g_l") val x0: Double? = null,
    val mode: String? = null,
)

data class TempTrendPoint(
    @SerializedName("batch_code") val batchCode: String,
    @SerializedName("target_temperature") val target: Double,
    @SerializedName("current_temperature") val current: Double,
)

data class PhTrendPoint(
    @SerializedName("batch_code") val batchCode: String,
    @SerializedName("target_ph") val target: Double,
    @SerializedName("current_ph") val current: Double,
)

data class YieldTrendPoint(
    @SerializedName("batch_code") val batchCode: String,
    @SerializedName("product_yield") val productYield: Double,
    @SerializedName("biomass_concentration") val biomass: Double,
)

data class DashboardSummaryDto(
    @SerializedName("total_batches") val totalBatches: Int = 0,
    @SerializedName("active_batches") val activeBatches: Int = 0,
    @SerializedName("completed_batches") val completedBatches: Int = 0,
    @SerializedName("status_breakdown") val statusBreakdown: Map<String, Int> = emptyMap(),
    @SerializedName("temperature_trend") val temperatureTrend: List<TempTrendPoint> = emptyList(),
    @SerializedName("ph_trend") val phTrend: List<PhTrendPoint> = emptyList(),
    @SerializedName("yield_trend") val yieldTrend: List<YieldTrendPoint> = emptyList(),
)

data class SimulateRequest(
    @SerializedName("mu_max") val muMax: Double,
    val ks: Double,
    @SerializedName("y_xs") val yXs: Double,
    @SerializedName("y_px") val yPx: Double,
    val x0: Double,
    val s0: Double,
    val p0: Double,
    @SerializedName("duration_hours") val durationHours: Double,
    val dt: Double,
)

data class SimulationSummary(
    @SerializedName("final_X") val finalX: Double = 0.0,
    @SerializedName("final_S") val finalS: Double = 0.0,
    @SerializedName("final_P") val finalP: Double = 0.0,
    @SerializedName("peak_growth_rate") val peakGrowthRate: Double = 0.0,
    val points: Int = 0,
)

data class SimulationResponse(
    @SerializedName("time_hours") val timeHours: List<Double> = emptyList(),
    @SerializedName("biomass_X") val biomass: List<Double> = emptyList(),
    @SerializedName("substrate_S") val substrate: List<Double> = emptyList(),
    @SerializedName("product_P") val product: List<Double> = emptyList(),
    val summary: SimulationSummary = SimulationSummary(),
)

data class AfieEvaluateRequest(
    @SerializedName("current_temperature") val currentTemperature: Double,
    @SerializedName("target_temperature") val targetTemperature: Double,
    @SerializedName("current_ph") val currentPh: Double,
    @SerializedName("target_ph") val targetPh: Double,
    @SerializedName("dissolved_oxygen") val dissolvedOxygen: Double,
    @SerializedName("elapsed_hours") val elapsedHours: Double,
    @SerializedName("create_alerts") val createAlerts: Boolean = false,
)

data class AfieFinding(
    val severity: String = "info",
    val category: String = "",
    val title: String = "",
    val message: String = "",
    val recommendation: String = "",
)

data class AfieEvaluateResponse(
    @SerializedName("overall_status") val overallStatus: String = "nominal",
    @SerializedName("findings_count") val findingsCount: Int = 0,
    val findings: List<AfieFinding> = emptyList(),
)

data class AiRecommendRequest(
    val organism: String,
    @SerializedName("current_temperature") val currentTemperature: Double,
    @SerializedName("target_temperature") val targetTemperature: Double,
    @SerializedName("current_ph") val currentPh: Double,
    @SerializedName("target_ph") val targetPh: Double,
    @SerializedName("dissolved_oxygen") val dissolvedOxygen: Double,
    @SerializedName("substrate_concentration") val substrateConcentration: Double,
    @SerializedName("biomass_concentration") val biomassConcentration: Double,
)

data class AiRecommendResponse(
    val source: String = "fallback",
    val model: String = "",
    @SerializedName("predicted_yield_gain_pct") val predictedYieldGainPct: Double? = null,
    @SerializedName("risk_level") val riskLevel: String = "low",
    val summary: String = "",
    val recommendations: List<String> = emptyList(),
)

data class AlertDto(
    val id: Int = 0,
    @SerializedName("batch_code") val batchCode: String? = null,
    val severity: String = "info",
    val category: String = "",
    val title: String = "",
    val message: String = "",
    val recommendation: String = "",
    @SerializedName("is_read") val isRead: Boolean = false,
    val state: String = "",
    val occurrences: Int = 1,
    @SerializedName("last_seen_at") val lastSeenAt: String? = null,
    @SerializedName("last_time_h") val lastTimeH: Double? = null,
)

data class UnreadCountResponse(
    @SerializedName("unread_count") val unreadCount: Int = 0,
)

data class CsvImportResponse(
    @SerializedName("created_count") val createdCount: Int = 0,
)

data class PhotoUploadResponse(
    @SerializedName("photo_url") val photoUrl: String? = null,
)

data class SyncDto(
    val token: String = "",
)

// ---- scientific analytics (GET /api/dashboard/analytics/, /api/glossary/) ----
data class KpiMeanDto(val mean: Double? = null, val n: Int = 0, val unit: String = "")

data class BatchKpisDto(
    @SerializedName("yp_s") val ypS: Double? = null,
    @SerializedName("yx_s") val yxS: Double? = null,
    val titre: Double? = null,
    val productivity: Double? = null,
    @SerializedName("duration_h") val durationH: Double? = null,
    @SerializedName("pct_of_theoretical") val pctOfTheoretical: Double? = null,
    @SerializedName("substrate_conversion_pct") val conversionPct: Double? = null,
    @SerializedName("max_mu_obs") val maxMuObs: Double? = null,
    @SerializedName("doubling_time_h") val doublingTimeH: Double? = null,
    @SerializedName("check_data") val checkData: Boolean = false,
    @SerializedName("check_data_reasons") val checkDataReasons: List<String> = emptyList(),
    @SerializedName("biomass_estimated") val biomassEstimated: Boolean = false,
    val frozen: Boolean = false,
    val samples: Int = 0,
    @SerializedName("theoretical_yps") val theoreticalYps: Double? = null,
)

data class BatchSpecDto(
    @SerializedName("pct_in_spec_overall") val pctOverall: Double? = null,
    @SerializedName("pct_in_spec_temperature") val pctTemperature: Double? = null,
    @SerializedName("pct_in_spec_ph") val pctPh: Double? = null,
    @SerializedName("pct_in_spec_dissolved_oxygen") val pctDo: Double? = null,
    @SerializedName("mean_abs_dev_temperature") val meanDevTemperature: Double? = null,
    @SerializedName("max_abs_dev_temperature") val maxDevTemperature: Double? = null,
    @SerializedName("mean_abs_dev_ph") val meanDevPh: Double? = null,
    @SerializedName("max_abs_dev_ph") val maxDevPh: Double? = null,
)

data class AnalyticsBatchDto(
    val id: Int = 0,
    @SerializedName("batch_code") val batchCode: String = "",
    val name: String = "",
    val status: String = "",
    @SerializedName("is_golden") val isGolden: Boolean = false,
    @SerializedName("has_readings") val hasReadings: Boolean = false,
    val kpis: BatchKpisDto = BatchKpisDto(),
    val spec: BatchSpecDto = BatchSpecDto(),
    val series: List<Double?> = emptyList(),
)

data class EnvelopeDto(
    val min: List<Double?> = emptyList(),
    val mean: List<Double?> = emptyList(),
    val max: List<Double?> = emptyList(),
)

data class BestBatchDto(@SerializedName("batch_code") val batchCode: String = "", val titre: Double = 0.0)

data class OrganismAnalyticsDto(
    val organism: String = "",
    @SerializedName("batch_count") val batchCount: Int = 0,
    @SerializedName("golden_count") val goldenCount: Int = 0,
    val product: String = "",
    @SerializedName("theoretical_yps") val theoreticalYps: Double? = null,
    @SerializedName("best_batch") val bestBatch: BestBatchDto? = null,
    val summary: Map<String, KpiMeanDto> = emptyMap(),
    val hours: List<Double> = emptyList(),
    val envelope: EnvelopeDto? = null,
    val batches: List<AnalyticsBatchDto> = emptyList(),
)

data class AnalyticsDto(
    val variable: String = "product_g_l",
    val unit: String = "",
    val organisms: List<OrganismAnalyticsDto> = emptyList(),
)

data class GlossaryTermDto(val term: String = "", val unit: String = "", val definition: String = "")

data class GlossaryDto(val terms: List<GlossaryTermDto> = emptyList())

// ---- Kinetic Simulator, batch mode (POST /api/digital-twin/v2/simulate/, GET /api/digital-twin/v2/presets/) ----
data class TwinPresetDto(
    val key: String = "",
    val label: String = "",
    val organism: String = "",
    val description: String = "",
    val params: Map<String, Any?> = emptyMap(),
)

data class TwinPresetsDto(val presets: List<TwinPresetDto> = emptyList())

data class TwinV2Summary(
    @SerializedName("final_X") val finalX: Double = 0.0,
    @SerializedName("final_S") val finalS: Double = 0.0,
    @SerializedName("final_P") val finalP: Double = 0.0,
    @SerializedName("peak_growth_rate") val peakGrowthRate: Double = 0.0,
    val titre: Double? = null,
    val productivity: Double? = null,
    @SerializedName("yp_s") val ypS: Double? = null,
    @SerializedName("time_to_95pct_substrate_h") val timeTo95: Double? = null,
    val points: Int = 0,
)

data class TwinMeasured(
    @SerializedName("time_hours") val timeHours: List<Double> = emptyList(),
    @SerializedName("biomass_X") val biomass: List<Double?> = emptyList(),
    @SerializedName("substrate_S") val substrate: List<Double?> = emptyList(),
    @SerializedName("product_P") val product: List<Double?> = emptyList(),
)

data class TwinFit(
    @SerializedName("rmse_X") val rmseX: Double? = null,
    @SerializedName("rmse_S") val rmseS: Double? = null,
    @SerializedName("rmse_P") val rmseP: Double? = null,
    @SerializedName("n_points") val n: Int = 0,
)

data class TwinCurveDto(
    @SerializedName("time_hours") val timeHours: List<Double> = emptyList(),
    @SerializedName("biomass_X") val biomass: List<Double> = emptyList(),
    @SerializedName("substrate_S") val substrate: List<Double> = emptyList(),
    @SerializedName("product_P") val product: List<Double> = emptyList(),
    val summary: TwinV2Summary = TwinV2Summary(),
)

data class TwinDeltaDto(
    @SerializedName("titre_g_l") val titre: Double? = null,
    @SerializedName("titre_pct") val titrePct: Double? = null,
    @SerializedName("productivity_g_l_h") val productivity: Double? = null,
    @SerializedName("time_to_95pct_substrate_h") val timeTo95: Double? = null,
)

data class TwinWhatIfDto(val baseline: TwinCurveDto = TwinCurveDto(), val whatif: TwinCurveDto = TwinCurveDto(), val delta: TwinDeltaDto = TwinDeltaDto(), val note: String = "")

data class TwinV2Dto(
    @SerializedName("time_hours") val timeHours: List<Double> = emptyList(),
    @SerializedName("biomass_X") val biomass: List<Double> = emptyList(),
    @SerializedName("substrate_S") val substrate: List<Double> = emptyList(),
    @SerializedName("product_P") val product: List<Double> = emptyList(),
    val mu: List<Double> = emptyList(),
    val temperature: List<Double> = emptyList(),
    val summary: TwinV2Summary = TwinV2Summary(),
    @SerializedName("inputs_source") val inputsSource: String = "parameters",
    val measured: TwinMeasured? = null,
    val fit: TwinFit? = null,
    val parameters: Map<String, Any?> = emptyMap(),
)


// ---- organisms, samples, per-batch KPIs (GET /api/organisms/, /api/batches/<id>/samples/, /api/batches/<id>/kpis/) ----
data class OrganismDto(
    val id: Int = 0,
    val name: String = "",
    @SerializedName("oxygen_requirement") val oxygenRequirement: String = "",
    @SerializedName("t_min") val tMin: Double = 0.0,
    @SerializedName("t_opt") val tOpt: Double = 0.0,
    @SerializedName("t_max") val tMax: Double = 0.0,
    @SerializedName("ph_min") val phMin: Double = 0.0,
    @SerializedName("ph_opt") val phOpt: Double = 0.0,
    @SerializedName("ph_max") val phMax: Double = 0.0,
    @SerializedName("do_min") val doMin: Double = 0.0,
    @SerializedName("do_alerts") val doAlerts: Boolean = true,
    @SerializedName("mu_max") val muMax: Double = 0.0,
    val ks: Double = 0.0,
    val yxs: Double = 0.0,
    val ypx: Double = 0.0,
    val kd: Double = 0.0,
    val m: Double = 0.0,
    val b: Double = 0.0,
    @SerializedName("lag_lambda") val lagLambda: Double = 0.0,
    @SerializedName("product_name") val productName: String = "",
)

data class SampleDto(
    val id: Int = 0,
    @SerializedName("time_h") val timeH: Double = 0.0,
    @SerializedName("biomass_g_l") val biomassGL: Double? = null,
    @SerializedName("biomass_value") val biomassValue: Double? = null,
    @SerializedName("biomass_estimated") val biomassEstimated: Boolean = false,
    @SerializedName("od600") val od600: Double? = null,
    @SerializedName("substrate_g_l") val substrateGL: Double? = null,
    @SerializedName("product_g_l") val productGL: Double? = null,
    @SerializedName("qc_verified") val qcVerified: Boolean = false,
    @SerializedName("qc_verified_by") val qcVerifiedBy: String? = null,
    @SerializedName("qc_verified_at") val qcVerifiedAt: String? = null,
)

data class ReadingRequest(
    @SerializedName("time_h") val timeH: Double,
    @SerializedName("temperature_c") val temperatureC: Double,
    val ph: Double,
    @SerializedName("do_pct") val doPct: Double,
)

data class ReadingsResponse(val count: Int = 0)

data class SamplesResponse(
    val count: Int = 0,
    val results: List<SampleDto> = emptyList(),
)

data class SampleRequest(
    @SerializedName("time_h") val timeH: Double,
    @SerializedName("biomass_g_l") val biomassGL: Double? = null,
    val od600: Double? = null,
    @SerializedName("biomass_method") val biomassMethod: String? = null,
    @SerializedName("substrate_g_l") val substrateGL: Double? = null,
    @SerializedName("product_g_l") val productGL: Double? = null,
)

data class BatchKpiResponse(
    val kpis: BatchKpisDto = BatchKpisDto(),
)
