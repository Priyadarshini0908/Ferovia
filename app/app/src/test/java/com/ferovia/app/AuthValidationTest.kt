package com.ferovia.app

import com.ferovia.app.data.local.UserSession
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AuthValidationTest {
    @Test
    fun sessionAllowsOnlyItsPermissionCodes() {
        val qc = UserSession(accessToken = "a", refreshToken = "r", role = "employee", designation = "QC Analyst",
            permissions = setOf("batch.view", "sample.manage"))
        assertTrue(qc.isLoggedIn)
        assertTrue(qc.can("sample.manage"))
        assertFalse(qc.can("batch.delete"))
        assertFalse(qc.isAdmin)
        assertEquals("QC Analyst", qc.title)
    }

    @Test
    fun accountTypeAloneGrantsNothingInTheApp() {
        // buttons follow the permission codes from the server, not the role name
        val admin = UserSession(accessToken = "a", refreshToken = "r", role = "admin")
        assertTrue(admin.isAdmin)
        assertFalse(admin.can("batch.delete"))
        assertEquals("Admin", admin.title)
    }
}
