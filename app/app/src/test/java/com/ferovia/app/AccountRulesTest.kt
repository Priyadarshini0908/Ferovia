package com.ferovia.app

import com.ferovia.app.data.local.UserSession
import com.ferovia.app.ui.PasswordRules
import com.ferovia.app.ui.RolePolicy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AccountRulesTest {
    @Test fun strongPassword_isAccepted() = assertNull(PasswordRules.problem("Fermenter#Batch42", "Fermenter#Batch42"))

    @Test fun weakPasswords_areRefused() {
        listOf("Ab1!", "alllowercase123!", "ALLUPPERCASE123!", "NoNumbers!Here", "NoSymbolHere123").forEach {
            assertEquals(it, PasswordRules.HINT, PasswordRules.problem(it, it))
        }
    }

    @Test fun mismatch_isReported() = assertEquals("Passwords do not match.", PasswordRules.problem("Fermenter#Batch42", "Fermenter#Batch43"))

    @Test fun newSession_isNotForcedToChange() = assertFalse(UserSession().mustChangePassword)
}

class SettingsAccessTest {
    @Test fun gearShowsOnlyForAccountsWithSomethingToManage() {
        assertTrue(RolePolicy.hasSettings(setOf("user.manage")))
        assertTrue(RolePolicy.hasSettings(setOf("organism.manage")))
        assertFalse(RolePolicy.hasSettings(setOf("batch.view", "batch.create")))
    }
}
