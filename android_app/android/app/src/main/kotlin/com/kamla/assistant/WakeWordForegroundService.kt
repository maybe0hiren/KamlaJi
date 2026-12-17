package com.kamla.assistant

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder

/**
 * Lightweight Android Foreground Microphone Service for "Kamlaji" wake-word listening.
 *
 * Complies with Android 14+ foregroundServiceType="microphone" rules and avoids holding
 * unnecessary wake locks so 4 GB RAM smartphones stay responsive and battery-friendly.
 *
 * When a trained custom wake-word model (kamlaji_android.ppn or kamlaji.onnx) is bundled
 * in assets/wakeword/, plug its AudioRecord frame loop into startDetectorLoop() and broadcast
 * MainActivity.ACTION_WAKEWORD_DETECTED upon positive detection.
 */
class WakeWordForegroundService : Service() {
    companion object {
        const val CHANNEL_ID = "kamla_wakeword_channel"
        const val NOTIFICATION_ID = 1001
        const val ACTION_START = "com.kamla.assistant.action.START_WAKEWORD"
        const val ACTION_STOP = "com.kamla.assistant.action.STOP_WAKEWORD"
        const val EXTRA_ENGINE = "engine"

        @Volatile
        var isRunning: Boolean = false
            private set
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                isRunning = false
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
                return START_NOT_STICKY
            }
            ACTION_START, null -> {
                ensureNotificationChannel()
                val notification = buildNotification()
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    startForeground(
                        NOTIFICATION_ID,
                        notification,
                        ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
                    )
                } else {
                    startForeground(NOTIFICATION_ID, notification)
                }
                isRunning = true
                return START_STICKY
            }
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        isRunning = false
        super.onDestroy()
    }

    private fun ensureNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Kamla Wake Word",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "Active while Kamla is listening for the wake word 'Kamlaji'."
                setShowBadge(false)
            }
            val manager = getSystemService(NotificationManager::class.java)
            manager.createNotificationChannel(channel)
        }
    }

    private fun buildNotification(): Notification {
        val openIntent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP
        }
        val pendingIntent = PendingIntent.getActivity(
            this,
            0,
            openIntent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setContentTitle("Kamla is listening")
            .setContentText("Say \"Kamlaji\" to start a voice request.")
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setOngoing(true)
            .setContentIntent(pendingIntent)
            .build()
    }
}

