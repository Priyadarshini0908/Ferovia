package com.ferovia.app

import com.ferovia.app.data.remote.dto.AnalyticsDto
import com.ferovia.app.data.remote.dto.GlossaryDto
import com.ferovia.app.ui.screens.dashboard.fmt
import com.ferovia.app.ui.screens.dashboard.mean
import com.google.gson.Gson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The analytics DTOs must map the backend's snake_case JSON, including null KPIs and null series gaps. */
class AnalyticsDtoTest {
    private val json = """
    {"variable":"product_g_l","unit":"g/L","organisms":[{"organism":"Escherichia coli","batch_count":2,"golden_count":1,
      "summary":{"yp_s":{"mean":0.25,"n":1,"unit":"g/g"},"yx_s":{"mean":null,"n":0,"unit":"g/g"}},
      "hours":[0.0,12.0,24.0],
      "envelope":{"min":[0.0,4.0,null],"mean":[0.0,5.0,null],"max":[0.0,6.0,null]},
      "batches":[{"id":3,"batch_code":"B-3","name":"n","status":"active","is_golden":false,"has_readings":true,
        "kpis":{"yp_s":0.25,"yx_s":null,"titre":9.9,"productivity":0.41,"duration_h":24.0},
        "spec":{"pct_in_spec_overall":87.5,"max_abs_dev_temperature":1.6},"series":[0.0,5.5,null]}]}]}
    """.trimIndent()

    @Test
    fun parsesOrganismAnalyticsWithNulls() {
        val d = Gson().fromJson(json, AnalyticsDto::class.java)
        val o = d.organisms.single()
        assertEquals("Escherichia coli", o.organism)
        assertEquals(0.25, o.mean("yp_s")!!, 1e-9)
        assertNull(o.mean("yx_s"))
        assertNull(o.mean("does_not_exist"))
        assertEquals(listOf(0.0, 5.5, null), o.batches.single().series)
        val b = o.batches.single()
        assertEquals(9.9, b.kpis.titre!!, 1e-9)
        assertNull(b.kpis.yxS)
        assertEquals(87.5, b.spec.pctOverall!!, 1e-9)
        assertNull(b.spec.pctTemperature)           // absent key -> null, not 0
        assertNull(o.envelope!!.max[2])
    }

    @Test
    fun formatsMissingValuesAsDash() {
        assertEquals("–", fmt(null))
        assertEquals("0.250 g/g", fmt(0.25, 3, "g/g"))
        assertEquals("12.5", fmt(12.5, 1))
    }

    @Test
    fun parsesGlossary() {
        val g = Gson().fromJson("""{"terms":[{"term":"Yp/s","unit":"g/g","definition":"x"}]}""", GlossaryDto::class.java)
        assertTrue(g.terms.single().term == "Yp/s" && g.terms.single().unit == "g/g")
    }
}
