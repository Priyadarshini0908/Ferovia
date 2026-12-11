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

    @Test fun baseModelSendsCoreFieldsOnlyAndRenamesParameters() {
        val (body, err) = buildTwinBody(defaults(), "base", null, null, null, null)
        assertNull(err)
        assertEquals(0.45, body!!["mu_opt"]); assertEquals(0.35, body["alpha"]); assertEquals(24.0, body["duration_hours"])
        assertEquals("base", body["model"]); assertFalse(body.containsKey("clear")); assertFalse(body.containsKey("preset"))
        assertFalse(body.containsKey("lag_h")); assertFalse(body.containsKey("t_opt"))   // extended-only fields are not sent for the base model
    }

    @Test fun simulatorHasNoPhDoOrFeedFields() {
        val keys = (TWIN_FIELDS.map { it.key } + ADV_FIELDS.map { it.key }).joinToString(" ")
        for (gone in listOf("ph", "dissolved_oxygen", "feed", "ki", "k_o", "v0", "v_max")) assertFalse("$gone must not exist: $keys", keys.split(" ").any { it.startsWith(gone) })
    }

    @Test fun presetSendsOnlyChangedFieldsAndClearsTemperature() {
        val p = TwinPresetDto("yeast", "Y", "S. cerevisiae", "d", mapOf("model" to "extended", "mu_opt" to 0.4, "temperature" to 30.0, "lag_h" to 1.5))
        val (vals, pm) = presetValues(p)
        assertEquals("extended", pm); assertEquals("0.4", vals["mu_max"]); assertEquals("30", vals["temperature"])
        val form = vals.toMutableMap()
        val (same, _) = buildTwinBody(form, pm, "yeast", vals, pm, null)
        assertEquals(setOf("preset"), same!!.keys)             // nothing edited -> only the preset name
        form["ks"] = "0.9"; form["temperature"] = ""           // edit Ks, clear the constant temperature
        val (edited, _) = buildTwinBody(form, pm, "yeast", vals, pm, 7)
        assertEquals(0.9, edited!!["ks"]); assertEquals(listOf("temperature"), edited["clear"]); assertEquals(7, edited["batch_id"]); assertEquals("yeast", edited["preset"])
    }

    @Test fun rejectsInvalidInputsClientSide() {
        fun err(model: String = "extended", mod: (MutableMap<String, String>) -> Unit): String? { val f = defaults(); mod(f); return buildTwinBody(f, model, null, null, null, null).second }
        assertNotNull(err { it["t_min"] = "40" })                          // Tmin >= Topt
        assertNotNull(err { it["mu_max"] = "abc" })
        assertNotNull(err { it["lag_h"] = "500" })                         // out of range
        assertNotNull(err("base") { it["dt"] = "0.1"; it["duration"] = "500" })   // > 2000 steps
        assertNull(err("base") { it["t_min"] = "40" })                     // extended-only fields are ignored for base
        assertTrue(err { it["lag_h"] = "" }!!.contains("required"))        // required extended field left blank
    }
}
