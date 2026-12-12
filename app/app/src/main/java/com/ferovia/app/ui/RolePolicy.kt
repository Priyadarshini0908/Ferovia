package com.ferovia.app.ui

/** What each role sees in the apps. Mirrors the server's permission classes (see backend core/permissions.py ROLE_CAPABILITIES). */
object RolePolicy {
    const val VIEWER = "viewer"
    const val OPERATOR = "operator"
    const val ADMIN = "admin"

    /** Create / edit / delete batches, add samples, acknowledge alerts. */
    fun canWrite(role: String) = role == ADMIN || role == OPERATOR
    fun isViewer(role: String) = !canWrite(role)
    fun canManageUsers(role: String) = role == ADMIN
    fun canEditOrganisms(role: String) = role == ADMIN

    /** AFIE evaluation and AI recommendations are hidden for Viewers (UI-level; the stateless endpoints stay open on the server). */
    fun canUseAfieAndAi(role: String) = canWrite(role)

    /** Bottom-navigation entries (test tags) visible to the role. */
    fun navTags(role: String): List<String> =
        listOf("nav_dashboard_tab", "nav_batches_tab", "nav_digital_twin_tab") +
            (if (canUseAfieAndAi(role)) listOf("nav_afie_tab") else emptyList()) +
            listOf("nav_alerts_tab", "nav_profile_tab")

    /** The batch PDF report can be downloaded by every signed-in role (generated on demand by the server). */
    fun canDownloadReport(role: String) = role == VIEWER || role == OPERATOR || role == ADMIN

    /** "My batches" is the operator's dashboard landing section. */
    fun showsMyBatches(role: String) = role == OPERATOR

    fun label(role: String) = role.replaceFirstChar { it.uppercase() }
}
