package com.newsdetector.fake_news_detector

import android.content.Intent
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

/**
 * Receives text and links shared from other apps (WhatsApp, browsers, ...) and
 * hands them to Flutter on the "fake_news_detector/share" channel:
 *  - Dart calls "getInitialShare" once at start (text that launched the app, or null);
 *  - "shared" is sent to Dart when text arrives while the app is already open.
 */
class MainActivity : FlutterActivity() {
    private var channel: MethodChannel? = null
    private var pendingShare: String? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val ch = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "fake_news_detector/share")
        ch.setMethodCallHandler { call, result ->
            if (call.method == "getInitialShare") {
                result.success(pendingShare)
                pendingShare = null
            } else {
                result.notImplemented()
            }
        }
        channel = ch
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) {
            pendingShare = sharedText(intent)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val text = sharedText(intent) ?: return
        val ch = channel
        if (ch != null) {
            ch.invokeMethod("shared", text)
        } else {
            pendingShare = text
        }
    }

    private fun sharedText(intent: Intent?): String? {
        if (intent == null || intent.action != Intent.ACTION_SEND) return null
        if (intent.type?.startsWith("text/") != true) return null
        val text = intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()
        if (text.isNullOrEmpty()) return null
        val subject = intent.getStringExtra(Intent.EXTRA_SUBJECT)?.trim()
        return if (subject.isNullOrEmpty() || text.contains(subject)) text else "$subject\n$text"
    }
}
