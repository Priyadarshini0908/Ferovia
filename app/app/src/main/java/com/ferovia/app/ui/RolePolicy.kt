package com.ferovia.app.ui

/**
 * What the apps show. Every control follows the signed-in user's permission codes (from the profile API), never the
 * account type or designation name. The server enforces the same codes (backend core/permission_codes.py).
 */
object RolePolicy {
    const val BATCH_VIEW = "batch.view"
    const val BATCH_CREATE = "batch.create"
    const val BATCH_EDIT = "batch.edit_setpoints"
    const val BATCH_COMPLETE = "batch.complete"
    const val BATCH_REOPEN = "batch.reopen"
    const val BATCH_DELETE = "batch.delete"
    const val SAMPLE_MANAGE = "sample.manage"
    const val ALERT_ACK = "alert.acknowledge"
    const val BATCH_OPERATE = "batch.operate"
    const val READING_ADD = "reading.add"
    const val SAMPLE_DELETE = "sample.delete"
    const val QC_VERIFY = "qc.verify"
    const val ALERT_THRESHOLDS = "alert.thresholds"
    const val SIMULATOR = "simulator.run"
    const val AI = "ai.recommend"
    const val REPORT = "report.generate"
    const val ORGANISMS = "organism.manage"
    const val USERS = "user.manage"

    /** Bottom-navigation entries (test tags) visible with these permissions. */
    fun navTags(perms: Set<String>): List<String> =
        listOf("nav_dashboard_tab", "nav_batches_tab") +
            (if (SIMULATOR in perms) listOf("nav_digital_twin_tab") else emptyList()) +
            (if (AI in perms) listOf("nav_afie_tab") else emptyList()) +
            listOf("nav_alerts_tab", "nav_profile_tab")

    /** Nothing beyond looking: the "view-only" banner. */
    fun isViewOnly(perms: Set<String>) = perms.none { it != BATCH_VIEW && it != "device.view" }

    fun canCreateBatch(perms: Set<String>) = BATCH_CREATE in perms
    fun canEditBatch(perms: Set<String>) = BATCH_EDIT in perms
    fun canUploadPhoto(perms: Set<String>) = BATCH_CREATE in perms || BATCH_EDIT in perms
    fun canDeleteBatch(perms: Set<String>) = BATCH_DELETE in perms
    fun canComplete(perms: Set<String>, status: String) = BATCH_COMPLETE in perms && !status.equals("completed", true)
    fun canReopen(perms: Set<String>, status: String) = BATCH_REOPEN in perms && status.equals("completed", true)
    /** Completed batches are locked for samples whatever the permissions. */
    fun canChangeSamples(perms: Set<String>, status: String) = SAMPLE_MANAGE in perms && !status.equals("completed", true)
    fun canDeleteSamples(perms: Set<String>, status: String) = SAMPLE_DELETE in perms && !status.equals("completed", true)
    /** QC sign-off does not change data, so it is also allowed on a completed batch. */
    fun canVerifySamples(perms: Set<String>) = QC_VERIFY in perms
    fun canAddReadings(perms: Set<String>, status: String) = READING_ADD in perms && !status.equals("completed", true)
    fun canStart(perms: Set<String>, status: String) = BATCH_OPERATE in perms && status.lowercase() in setOf("planned", "paused")
    fun canPause(perms: Set<String>, status: String) = BATCH_OPERATE in perms && status.equals("active", true)
    fun canAbort(perms: Set<String>, status: String) = BATCH_OPERATE in perms && status.lowercase() in setOf("planned", "active", "paused")
    /** Batch form inputs that are measurements: on an existing batch only who records them may change them. */
    fun lockedFields(perms: Set<String>): Set<String> =
        (if (READING_ADD in perms) emptySet() else setOf("current_temp", "current_ph", "do")) +
            (if (SAMPLE_MANAGE in perms) emptySet() else setOf("substrate", "biomass"))
    fun canAcknowledge(perms: Set<String>) = ALERT_ACK in perms
    fun canDownloadReport(perms: Set<String>) = REPORT in perms
    fun canSimulate(perms: Set<String>) = SIMULATOR in perms
    fun canUseAfieAndAi(perms: Set<String>) = AI in perms
    fun canEditAllOrganismFields(perms: Set<String>) = ORGANISMS in perms
    /** Presets screen: everything with organism.manage, only the alert limits with alert.thresholds. */
    fun canEditOrganisms(perms: Set<String>) = ORGANISMS in perms || ALERT_THRESHOLDS in perms
    fun canManageUsers(perms: Set<String>) = USERS in perms
    fun hasSettings(perms: Set<String>) = canManageUsers(perms) || canEditOrganisms(perms)

    /** Form status choices: the current one plus the changes these permissions allow ("" = new batch). */
    fun formStatuses(all: List<String>, perms: Set<String>, current: String) = all.filter { to ->
        when {
            to == current -> true
            to == "completed" -> BATCH_COMPLETE in perms
            current == "completed" -> BATCH_REOPEN in perms
            else -> (current.isEmpty() && to == "planned") || BATCH_OPERATE in perms
        }
    }

    /** "Signed in as <name> · <title>" */
    fun title(designation: String, role: String) = designation.ifBlank { if (role == "admin") "Admin" else "No designation yet" }
}
