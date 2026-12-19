package com.ferovia.app

import com.ferovia.app.ui.screens.afie.AFIE_FIELDS
import com.ferovia.app.ui.screens.afie.parseAfieInputs
import com.ferovia.app.ui.screens.batches.BATCH_NUM_FIELDS
import com.ferovia.app.ui.screens.batches.FormResult
import com.ferovia.app.ui.screens.batches.validateBatchForm
import com.ferovia.app.ui.screens.twin.TWIN_FIELDS
import com.ferovia.app.ui.screens.twin.parseTwinInputs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class FeatureValidationTest {
    private val goodNums = BATCH_NUM_FIELDS.associate { it.key to it.default }

    @Test fun batchForm_valid_returnsRequest() {
        val r = validateBatchForm(" B-1 ", "Name", "Yeast", "active", "n", goodNums)
        assertTrue(r is FormResult.Ok)
        assertEquals("B-1", (r as FormResult.Ok).request.batchCode)
    }

    @Test fun batchForm_blankCode_rejected() {
        val r = validateBatchForm("  ", "Name", "Yeast", "active", "", goodNums)
        assertEquals("Batch code is required.", (r as FormResult.Invalid).message)
    }

    @Test fun batchForm_phOutOfRange_rejected() {
        val r = validateBatchForm("B", "N", "O", "active", "", goodNums + ("target_ph" to "15"))
        assertTrue((r as FormResult.Invalid).message.contains("Target pH"))
    }

    @Test fun batchForm_nonNumeric_rejected() {
        val r = validateBatchForm("B", "N", "O", "active", "", goodNums + ("volume" to "abc"))
        assertTrue((r as FormResult.Invalid).message.contains("must be a number"))
    }

    @Test fun batchForm_boundaryValuesAccepted() {
        val r = validateBatchForm("B", "N", "O", "planned", "", goodNums + ("target_ph" to "14") + ("do" to "0"))
        assertTrue(r is FormResult.Ok)
    }

    @Test fun twin_defaults_parse() {
        val (req, err) = parseTwinInputs(TWIN_FIELDS.associate { it.key to it.default })
        assertNull(err); assertNotNull(req); assertEquals(0.45, req!!.muMax, 1e-9)
    }

    @Test fun twin_muMaxZero_rejected() {
        val (req, err) = parseTwinInputs(TWIN_FIELDS.associate { it.key to it.default } + ("mu_max" to "0"))
        assertNull(req); assertTrue(err!!.contains("μmax"))
    }

    @Test fun afie_defaults_parse() {
        val (d, err) = parseAfieInputs(AFIE_FIELDS.associate { it.key to it.default })
        assertNull(err); assertEquals(30.0, d!!["current_temp"]!!, 1e-9)
    }

    @Test fun afie_phAbove14_rejected() {
        val (d, err) = parseAfieInputs(AFIE_FIELDS.associate { it.key to it.default } + ("current_ph" to "14.5"))
        assertNull(d); assertTrue(err!!.contains("pH"))
    }
}

class SampleAndScienceFormTest {
    private val goodNums = com.ferovia.app.ui.screens.batches.BATCH_NUM_FIELDS.associate { it.key to it.default } +
        com.ferovia.app.ui.screens.batches.BATCH_SCI_FIELDS.associate { it.key to it.default }

    @Test fun batchForm_sciFieldsAreSent() {
        val r = validateBatchForm("B", "N", "Yeast", "active", "", goodNums + ("s0" to "35"), "glucose", "batch", 3) as FormResult.Ok
        assertEquals(35.0, r.request.s0!!, 1e-9); assertEquals(1.0, r.request.x0!!, 1e-9)
        assertEquals("glucose", r.request.substrateName); assertEquals(3, r.request.organismRef)
    }

    @Test fun batchForm_s0OutOfRange_rejected() {
        val r = validateBatchForm("B", "N", "O", "active", "", goodNums + ("s0" to "-1"))
        assertTrue((r as FormResult.Invalid).message.contains("S0"))
    }

    @Test fun sample_odOnly_isMarkedOd600() {
        val r = com.ferovia.app.ui.screens.batches.validateSample(mapOf("time_h" to "4", "od600" to "2.5")) as com.ferovia.app.ui.screens.batches.SampleResult.Ok
        assertEquals("OD600", r.request.biomassMethod); assertNull(r.request.biomassGL); assertEquals(2.5, r.request.od600!!, 1e-9)
    }

    @Test fun sample_dcw_winsOverOd() {
        val r = com.ferovia.app.ui.screens.batches.validateSample(mapOf("time_h" to "4", "biomass_g_l" to "3", "od600" to "2")) as com.ferovia.app.ui.screens.batches.SampleResult.Ok
        assertEquals("DCW", r.request.biomassMethod)
    }

    @Test fun sample_biomassOrOd600IsEnough() {
        val v = { m: Map<String, String> -> com.ferovia.app.ui.screens.batches.validateSample(m) }
        assertTrue(v(mapOf("time_h" to "2", "biomass_g_l" to "1.2")) is com.ferovia.app.ui.screens.batches.SampleResult.Ok)
        assertTrue(v(mapOf("time_h" to "2", "od600" to "0.8")) is com.ferovia.app.ui.screens.batches.SampleResult.Ok)
        assertTrue(v(mapOf("time_h" to "2", "substrate_g_l" to "20")) is com.ferovia.app.ui.screens.batches.SampleResult.Invalid)   // neither biomass nor OD600
    }

    @Test fun sample_needsTimeAndOneValue() {
        assertTrue(com.ferovia.app.ui.screens.batches.validateSample(mapOf("biomass_g_l" to "1")) is com.ferovia.app.ui.screens.batches.SampleResult.Invalid)
        assertTrue(com.ferovia.app.ui.screens.batches.validateSample(mapOf("time_h" to "1")) is com.ferovia.app.ui.screens.batches.SampleResult.Invalid)
        assertTrue(com.ferovia.app.ui.screens.batches.validateSample(mapOf("time_h" to "1", "product_g_l" to "-2")) is com.ferovia.app.ui.screens.batches.SampleResult.Invalid)
    }

    @Test fun useBatch_fillsS0X0AndTemperature() {
        val b = com.ferovia.app.data.remote.dto.BatchDto(s0 = 40.0, x0 = 0.5, targetTemperature = 30.0)
        val o = com.ferovia.app.data.remote.dto.OrganismDto(muMax = 0.4, ks = 1.0, tMin = 5.0, tOpt = 30.0, tMax = 42.0)
        val v = com.ferovia.app.ui.screens.twin.batchFillValues(b, o, 17.2)
        assertEquals("40", v["s0"]); assertEquals("0.5", v["x0"]); assertEquals("30", v["temperature"])
        assertEquals("0.4", v["mu_max"]); assertEquals("18", v["duration"])
        assertNull(com.ferovia.app.ui.screens.twin.batchFillValues(b, null, 0.0)["mu_max"])
        val legacy = com.ferovia.app.data.remote.dto.BatchDto(s0 = null, x0 = null, targetTemperature = 30.0)
        assertNull(com.ferovia.app.ui.screens.twin.batchFillValues(legacy, null, 0.0)["s0"])   // never fills a field with "null"
    }
}

class RolePolicyTest {
    private val p = com.ferovia.app.ui.RolePolicy
    // the seeded designations (backend core/permission_codes.py)
    private val operator = setOf("batch.view", "batch.operate", "reading.add", "alert.acknowledge", "device.view")
    private val qc = setOf("batch.view", "sample.manage", "qc.verify", "report.generate")
    private val engineer = setOf("batch.view", "batch.create", "batch.edit_setpoints", "batch.complete", "simulator.run", "ai.recommend",
        "report.generate", "device.view", "alert.thresholds")
    // Admin holds every code except qc.verify (segregation of duties: only a QC Analyst verifies samples)
    private val admin = engineer + setOf("batch.operate", "reading.add", "alert.acknowledge", "sample.manage", "sample.delete",
        "batch.reopen", "batch.delete", "device.manage", "organism.manage", "user.manage")

    @Test fun processOperator_runsBatches_butCannotPlanSampleSimulateOrReport() {
        assertTrue(p.canStart(operator, "planned") && p.canStart(operator, "paused") && p.canPause(operator, "active") && p.canAbort(operator, "active"))
        assertTrue(!p.canStart(operator, "active") && !p.canAbort(operator, "completed") && !p.canAbort(operator, "aborted"))
        assertTrue(p.canAddReadings(operator, "active") && !p.canAddReadings(operator, "completed") && p.canAcknowledge(operator))
        assertTrue(!p.canCreateBatch(operator) && !p.canEditBatch(operator) && !p.canComplete(operator, "active") && !p.canDeleteBatch(operator))
        assertTrue(!p.canChangeSamples(operator, "active") && !p.canDownloadReport(operator) && !p.canSimulate(operator) && !p.canUseAfieAndAi(operator))
        assertEquals(listOf("nav_dashboard_tab", "nav_batches_tab", "nav_alerts_tab", "nav_profile_tab"), p.navTags(operator))
    }

    @Test fun qcAnalyst_checksSamples_butCannotRunPlanCompleteOrDelete() {
        assertTrue(p.canChangeSamples(qc, "active") && p.canVerifySamples(qc) && p.canDownloadReport(qc))
        assertTrue(!p.canChangeSamples(qc, "completed") && !p.canDeleteSamples(qc, "active") && !p.canComplete(qc, "active") && !p.canAcknowledge(qc))
        assertTrue(!p.canCreateBatch(qc) && !p.canStart(qc, "planned") && !p.canAddReadings(qc, "active") && !p.canSimulate(qc) && !p.canUseAfieAndAi(qc))
        assertTrue("nav_digital_twin_tab" !in p.navTags(qc) && "nav_afie_tab" !in p.navTags(qc))
    }

    @Test fun processEngineer_plans_butCannotRunSampleReopenOrDelete() {
        assertTrue(p.canCreateBatch(engineer) && p.canEditBatch(engineer) && p.canComplete(engineer, "active") && p.canUseAfieAndAi(engineer) && p.canSimulate(engineer))
        assertTrue(!p.canStart(engineer, "planned") && !p.canPause(engineer, "active") && !p.canAbort(engineer, "active") && !p.canReopen(engineer, "completed"))
        assertTrue(!p.canAddReadings(engineer, "active") && !p.canChangeSamples(engineer, "active") && !p.canAcknowledge(engineer) && !p.canDeleteBatch(engineer))
        assertTrue(p.canEditOrganisms(engineer) && !p.canEditAllOrganismFields(engineer) && !p.canManageUsers(engineer))
        assertEquals(setOf("current_temp", "current_ph", "do", "substrate", "biomass"), p.lockedFields(engineer))
    }

    @Test fun admin_hasEverything() {
        assertTrue(p.canDeleteBatch(admin) && p.canManageUsers(admin) && p.canEditAllOrganismFields(admin) && p.canDeleteSamples(admin, "active"))
        assertTrue(p.lockedFields(admin).isEmpty())
        assertEquals(6, p.navTags(admin).size)
    }

    @Test fun noDesignation_canOnlyView() {
        val none = setOf("batch.view")
        assertTrue(p.isViewOnly(none) && !p.isViewOnly(qc))
        assertTrue(!p.canCreateBatch(none) && !p.canEditBatch(none) && !p.canComplete(none, "active") && !p.canDeleteBatch(none))
        assertTrue(!p.canChangeSamples(none, "active") && !p.canAcknowledge(none) && !p.canDownloadReport(none) && !p.canSimulate(none) && !p.canUseAfieAndAi(none))
        assertEquals(listOf("nav_dashboard_tab", "nav_batches_tab", "nav_alerts_tab", "nav_profile_tab"), p.navTags(none))
    }

    @Test fun statusChoices_followPermissions_andBadgeShowsDesignation() {
        val all = listOf("planned", "active", "paused", "completed", "aborted")
        assertEquals(listOf("planned", "completed"), p.formStatuses(all, engineer, ""))   // creating a finished batch needs batch.complete
        assertEquals(listOf("active", "completed"), p.formStatuses(all, engineer, "active"))
        assertEquals(listOf("completed"), p.formStatuses(all, engineer, "completed"))
        assertEquals(all, p.formStatuses(all, admin, "active"))
        assertEquals("QC Analyst", p.title("QC Analyst", "employee"))
        assertEquals("Admin", p.title("", "admin"))
        assertEquals("No designation yet", p.title("", "employee"))
    }
}
