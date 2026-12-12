package com.ferovia.app.ui.screens.batches

import android.app.DownloadManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.Uri
import android.os.Environment
import androidx.core.content.ContextCompat

/** Server route of the PDF report of one batch. */
fun reportUrl(apiBase: String, batchId: Int): String = apiBase.trimEnd('/') + "/api/batches/$batchId/report.pdf"

/** Download file name: only letters, digits, dot, dash and underscore survive (the batch code is user text). */
fun reportFileName(batchCode: String): String {
    val safe = batchCode.replace(Regex("[^A-Za-z0-9._-]+"), "_").trim('_').ifEmpty { "batch" }
    return "ferovia-report-$safe.pdf"
}

/**
 * Enqueues the report in the public Downloads folder through DownloadManager (shows its own progress notification) and,
 * when the download finishes, opens it with whichever PDF viewer is installed. Returns the download id.
 */
fun downloadReport(ctx: Context, url: String, token: String, fileName: String, onDone: (opened: Boolean) -> Unit): Long {
    val dm = ctx.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
    val req = DownloadManager.Request(Uri.parse(url))
        .addRequestHeader("Authorization", "Bearer $token")
        .addRequestHeader("Accept", "application/pdf")
        .setTitle(fileName)
        .setMimeType("application/pdf")
        .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
        .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName)
    val id = dm.enqueue(req)
    val receiver = object : BroadcastReceiver() {
        override fun onReceive(c: Context, intent: Intent) {
            if (intent.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1L) != id) return
            runCatching { ctx.unregisterReceiver(this) }
            val uri = dm.getUriForDownloadedFile(id)
            if (uri == null) { onDone(false); return }
            val view = Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/pdf")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
            onDone(runCatching { ctx.startActivity(view) }.isSuccess)
        }
    }
    ContextCompat.registerReceiver(ctx, receiver, IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE), ContextCompat.RECEIVER_EXPORTED)
    return id
}
