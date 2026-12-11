package com.ferovia.app

import com.ferovia.app.data.remote.dto.TwinPresetDto
import com.ferovia.app.ui.screens.twin.ADV_FIELDS
import com.ferovia.app.ui.screens.twin.TWIN_FIELDS
import com.ferovia.app.ui.screens.twin.buildTwinBody
import com.ferovia.app.ui.screens.twin.presetValues
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TwinV2BodyTest {
    private fun defaults() = (TWIN_FIELDS.associate { it.key to it.default } + ADV_FIELDS.associate { it.key to it.default }).toMutableMap()

    @Test fun customSendsCoreFieldsAndRenamesParameters() {
        val (body, err) = buildTwinBody(defaults(), "none", null, null, null, null)
        assertNull(err)
        assertEquals(0.45, body!!["mu_opt"]); assertEquals(0.35, body["alpha"]); assertEquals(24.0, body["duration_hours"])
        assertEquals("none", body["feed_mode"]); assertFalse(body.containsKey("clear")); assertFalse(body.containsKey("preset"))
        assertFalse(body.containsKey("ki"))   // blank optional fields are simply not sent
    }

    @Test fun presetSendsOnlyChangedFieldsSoPresetProfilesSurvive() {
        val p = TwinPresetDto("penicillin", "P", "Penicillium", "d", mapOf("mu_opt" to 0.16, "ph" to 6.5, "ki" to 120.0, "feed_mode" to "constant", "feed_f0" to 0.012, "feed_sf" to 300.0))
        val (vals, fm) = presetValues(p)
        assertEquals("0.16", vals["mu_max"]); assertEquals("6.5", vals["ph"]); assertEquals("120", vals["ki"])
        val form = vals.toMutableMap()
        val (same, _) = buildTwinBody(form, fm, "penicillin", vals, fm, null)
        assertEquals(setOf("preset"), same!!.keys)           // nothing edited -> only the preset name (pH profile stays active)
        form["ks"] = "0.9"; form["ki"] = ""                  // edit Ks, clear Ki
        val (edited, _) = buildTwinBody(form, fm, "penicillin", vals, fm, 7)
        assertEquals(0.9, edited!!["ks"]); assertEquals(listOf("ki"), edited["clear"]); assertEquals(7, edited["batch_id"]); assertEquals("penicillin", edited["preset"])
    }

    @Test fun rejectsInvalidInputsClientSide() {
        fun err(mod: (MutableMap<String, String>) -> Unit, feed: String = "none"): String? { val f = defaults(); mod(f); return buildTwinBody(f, feed, null, null, null, null).second }
        assertNotNull(err({ it["t_min"] = "40" }))                       // Tmin >= Topt
        assertNotNull(err({ it["ph_max"] = "5" }))                       // pHmax <= pHopt
        assertNotNull(err({ it["mu_max"] = "abc" }))
        assertNotNull(err({ it["k_o"] = "150" }))                        // out of range
        assertNotNull(err({ it["dt"] = "0.1"; it["duration"] = "500" })) // > 2000 steps
        assertNotNull(err({}, feed = "constant"))                        // feed rate/Sf are 0
        assertNull(err({ it["feed_f0"] = "0.2"; it["feed_sf"] = "300" }, feed = "constant"))
        assertTrue(err({ it["lag_h"] = "" })!!.contains("required"))     // required advanced field left blank
    }
}
