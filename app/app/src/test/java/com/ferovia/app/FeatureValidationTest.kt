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
