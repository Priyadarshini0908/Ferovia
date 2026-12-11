package com.ferovia.app

import com.ferovia.app.data.local.UserSession
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AuthValidationTest {
    @Test
    fun viewerSessionIsReadOnly() {
        val viewer = UserSession(accessToken = "a", refreshToken = "r", role = "viewer")
        assertTrue(viewer.isLoggedIn)
        assertFalse(viewer.canWrite)
        assertFalse(viewer.isAdmin)
    }

    @Test
    fun operatorSessionCanWriteButNotAdmin() {
        val op = UserSession(accessToken = "a", refreshToken = "r", role = "operator")
        assertTrue(op.canWrite)
        assertFalse(op.isAdmin)
    }

    @Test
    fun adminSessionHasFullPermissions() {
        val admin = UserSession(accessToken = "a", refreshToken = "r", role = "admin")
        assertTrue(admin.canWrite)
        assertTrue(admin.isAdmin)
    }
}
