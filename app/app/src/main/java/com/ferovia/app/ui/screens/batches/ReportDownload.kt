package com.ferovia.app.ui.screens.batches

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import okhttp3.Request
import java.io.File
import java.io.InputStream

/** Server route of the PDF report of one batch. */
fun reportUrl(apiBase: String, batchId: Int): String = apiBase.trimEnd('/') + "/api/batches/$batchId/report.pdf"

/** Saved file name "Ferovia_<batch_code>_report.pdf": only letters, digits, dot, dash and underscore survive (the code is user text). */
fun reportFileName(batchCode: String): String {
    val safe = batchCode.replace(Regex("[^A-Za-z0-9._-]+"), "_").trim('_').ifEmpty { "batch" }
    return "Ferovia_${safe}_report.pdf"
}

/** The authenticated request for the report: JWT bearer header (the old DownloadManager request had none, hence HTTP 401). */
fun buildReportRequest(url: String, token: String): Request =
    Request.Builder().url(url).get()
        .header("Authorization", "Bearer $token")
        .header("Accept", "*/*")   // DRF content negotiation answers 406 to "application/pdf"
        .build()

/** Writes the PDF into the public Downloads folder and returns a content Uri (MediaStore on Android 10+). */
fun savePdfToDownloads(ctx: Context, fileName: String, data: InputStream): Uri? {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, fileName)
            put(MediaStore.Downloads.MIME_TYPE, "application/pdf")
            put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val resolver = ctx.contentResolver
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return null
        return try {
            resolver.openOutputStream(uri)?.use { out -> data.copyTo(out) } ?: return null
            resolver.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
            uri
        } catch (e: Exception) { runCatching { resolver.delete(uri, null, null) }; null }
    }
    // Android 8/9: public Downloads file (WRITE_EXTERNAL_STORAGE up to API 28), then ask the media scanner for a content Uri.
    return try {
        val dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS).apply { mkdirs() }
        val f = File(dir, fileName)
        f.outputStream().use { out -> data.copyTo(out) }
        var result: Uri? = Uri.fromFile(f)
        val latch = java.util.concurrent.CountDownLatch(1)
        MediaScannerConnection.scanFile(ctx, arrayOf(f.absolutePath), arrayOf("application/pdf")) { _, u -> if (u != null) result = u; latch.countDown() }
        latch.await(3, java.util.concurrent.TimeUnit.SECONDS)
        result
    } catch (e: Exception) { null }
}

/** Opens the saved PDF in a viewer through the content Uri; false when no PDF app exists. */
fun openPdf(ctx: Context, uri: Uri): Boolean {
    val view = Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/pdf")
        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
    return runCatching { ctx.startActivity(view) }.isSuccess
}
