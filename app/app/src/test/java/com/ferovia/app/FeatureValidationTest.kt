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

    @Test fun viewer_hasNoWriteControls() {
        assertTrue(!p.canWrite("viewer")); assertTrue(p.isViewer("viewer"))
        assertTrue(!p.canUseAfieAndAi("viewer")); assertTrue(!p.canManageUsers("viewer")); assertTrue(!p.canEditOrganisms("viewer"))
    }

    @Test fun viewer_navHasNoAfie_butSimulatorAndAlerts() {
        val tags = p.navTags("viewer")
        assertEquals(listOf("nav_dashboard_tab", "nav_batches_tab", "nav_digital_twin_tab", "nav_alerts_tab", "nav_profile_tab"), tags)
    }

    @Test fun operator_canWrite_butNotManageUsers() {
        assertTrue(p.canWrite("operator")); assertTrue(p.canUseAfieAndAi("operator"))
        assertTrue(!p.canManageUsers("operator")); assertTrue(!p.canEditOrganisms("operator"))
        assertTrue(p.showsMyBatches("operator")); assertTrue("nav_afie_tab" in p.navTags("operator"))
    }

    @Test fun admin_hasEverything() {
        assertTrue(p.canWrite("admin") && p.canManageUsers("admin") && p.canEditOrganisms("admin"))
        assertTrue(!p.showsMyBatches("admin")); assertEquals(6, p.navTags("admin").size)
    }

    @Test fun unknownRole_isTreatedAsViewer() {
        assertTrue(p.isViewer("")); assertTrue(!p.canWrite("superuser"))
    }

    @Test fun sessionCanWrite_matchesPolicy() {
        listOf("viewer", "operator", "admin").forEach { r ->
            assertEquals(p.canWrite(r), com.ferovia.app.data.local.UserSession(role = r).canWrite)
        }
    }

    @Test fun organismEdit_parsesNumbersOnly() {
        val ok = com.ferovia.app.ui.screens.organisms.ORG_FIELDS.associate { it.key to "1.5" }
        assertEquals(15, com.ferovia.app.ui.screens.organisms.parseOrganismEdit(ok).first!!.size)
        assertNull(com.ferovia.app.ui.screens.organisms.parseOrganismEdit(ok + ("ks" to "x")).first)
    }

    @Test fun shortDate_formats() {
        assertEquals("2026-12-12 09:15", com.ferovia.app.ui.screens.profile.shortDate("2026-12-12T09:15:33Z", "-"))
        assertEquals("Never", com.ferovia.app.ui.screens.profile.shortDate(null, "Never"))
    }
}

class SampleEditTest {
    @Test fun editJson_sendsExplicitNullsSoFieldsCanBeCleared() {
        val req = com.ferovia.app.ui.screens.batches.validateSample(mapOf("time_h" to "6", "od600" to "0.8", "substrate_g_l" to "12")) as com.ferovia.app.ui.screens.batches.SampleResult.Ok
        val j = com.ferovia.app.ui.screens.batches.sampleEditJson(req.request)
        assertTrue(j.contains("\"biomass_g_l\":null") && j.contains("\"od600\":0.8") && j.contains("\"product_g_l\":null") && j.contains("\"biomass_method\":\"OD600\""))
        assertTrue(j.contains("\"time_h\":6.0"))
    }

    @Test fun biomassTakesPriorityOverOd600() {
        val ok = com.ferovia.app.ui.screens.batches.validateSample(mapOf("time_h" to "2", "biomass_g_l" to "1.5", "od600" to "9")) as com.ferovia.app.ui.screens.batches.SampleResult.Ok
        assertEquals("DCW", ok.request.biomassMethod)
        assertEquals(1.5, ok.request.biomassGL!!, 1e-9)
    }
}

class ReportDownloadTest {
    @Test fun url_isBatchReportPdfRoute() {
        assertEquals("https://x.onrender.com/api/batches/7/report.pdf", com.ferovia.app.ui.screens.batches.reportUrl("https://x.onrender.com/", 7))
        assertEquals("http://10.0.2.2:8000/api/batches/1/report.pdf", com.ferovia.app.ui.screens.batches.reportUrl("http://10.0.2.2:8000", 1))
    }

    @Test fun request_carriesBearerTokenAndAcceptsPdf() {
        val r = com.ferovia.app.ui.screens.batches.buildReportRequest("https://x.onrender.com/api/batches/7/report.pdf", "tok123")
        assertEquals("Bearer tok123", r.header("Authorization"))   // the DownloadManager request had no header: HTTP 401
        assertEquals("*/*", r.header("Accept"))   // "application/pdf" makes DRF answer HTTP 406
        assertEquals("GET", r.method)
        assertEquals("https://x.onrender.com/api/batches/7/report.pdf", r.url.toString())
    }

    @Test fun fileName_isSanitised() {
        assertEquals("Ferovia_FERM-2026-001_report.pdf", com.ferovia.app.ui.screens.batches.reportFileName("FERM-2026-001"))
        assertEquals("Ferovia_A_b_x_.._y_report.pdf", com.ferovia.app.ui.screens.batches.reportFileName("A<b>&\"x\"/../y"))
        assertEquals("Ferovia_batch_report.pdf", com.ferovia.app.ui.screens.batches.reportFileName("   "))
    }

    @Test fun everyRoleSeesTheDownloadButton_butOnlyWritersSeeEditControls() {
        val p = com.ferovia.app.ui.RolePolicy
        listOf("viewer", "operator", "admin").forEach { assertTrue(p.canDownloadReport(it)) }
        assertTrue(!p.canWrite("viewer"))
    }
}
