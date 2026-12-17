package com.kamla.assistant

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel

/**
 * Bridges Flutter's WakeWordService to the native Kotlin WakeWordForegroundService.
 */
class MainActivity : FlutterActivity() {
    companion object {
        const val METHOD_CHANNEL = "com.kamla.assistant/wakeword_methods"
        const val EVENT_CHANNEL = "com.kamla.assistant/wakeword_events"
        const val ACTION_WAKEWORD_DETECTED = "com.kamla.assistant.WAKEWORD_DETECTED"
    }

    private var eventSink: EventChannel.EventSink? = null
    private var wakeReceiver: BroadcastReceiver? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, METHOD_CHANNEL)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "startWakeWordService" -> {
                        val engine = call.argument<String>("engine") ?: "speech_trigger"
                        val intent = Intent(this, WakeWordForegroundService::class.java).apply {
                            action = WakeWordForegroundService.ACTION_START
                            putExtra(WakeWordForegroundService.EXTRA_ENGINE, engine)
                        }
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                            startForegroundService(intent)
                        } else {
                            startService(intent)
                        }
                        result.success(true)
                    }
                    "stopWakeWordService" -> {
                        val intent = Intent(this, WakeWordForegroundService::class.java).apply {
                            action = WakeWordForegroundService.ACTION_STOP
                        }
                        startService(intent)
                        result.success(true)
                    }
                    "isRunning" -> {
                        result.success(WakeWordForegroundService.isRunning)
                    }
                    "hasCustomModelAsset" -> {
                        val hasModel = hasWakeWordModelAsset()
                        result.success(hasModel)
                    }
                    else -> result.notImplemented()
                }
            }

        EventChannel(flutterEngine.dartExecutor.binaryMessenger, EVENT_CHANNEL)
            .setStreamHandler(object : EventChannel.StreamHandler {
                override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
                    eventSink = events
                    registerWakeReceiver()
                }

                override fun onCancel(arguments: Any?) {
                    unregisterWakeReceiver()
                    eventSink = null
                }
            })
    }

    private fun hasWakeWordModelAsset(): Boolean {
        return try {
            val files = assets.list("flutter_assets/assets/wakeword") ?: emptyArray()
            files.any { it.endsWith(".ppn") || it.endsWith(".onnx") }
        } catch (_: Exception) {
            false
        }
    }

    private fun registerWakeReceiver() {
        if (wakeReceiver != null) return
        wakeReceiver = object : BroadcastReceiver() {
            override fun onReceive(context: Context?, intent: Intent?) {
                if (intent?.action == ACTION_WAKEWORD_DETECTED) {
                    val phrase = intent.getStringExtra("phrase") ?: "Kamlaji"
                    eventSink?.success(mapOf("event" to "detected", "phrase" to phrase))
                }
            }
        }
        val filter = IntentFilter(ACTION_WAKEWORD_DETECTED)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(wakeReceiver, filter, RECEIVER_NOT_EXPORTED)
        } else {
            registerReceiver(wakeReceiver, filter)
        }
    }

    private fun unregisterWakeReceiver() {
        wakeReceiver?.let {
            try {
                unregisterReceiver(it)
            } catch (_: IllegalArgumentException) {
            }
        }
        wakeReceiver = null
    }

    override fun onDestroy() {
        unregisterWakeReceiver()
        super.onDestroy()
    }
}

