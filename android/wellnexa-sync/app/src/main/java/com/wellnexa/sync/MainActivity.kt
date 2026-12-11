package com.wellnexa.sync

import android.os.Bundle
import android.widget.Button
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.health.connect.client.PermissionController
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDate

class MainActivity : AppCompatActivity() {

    private lateinit var hc: HealthConnectManager
    private lateinit var api: WellNexaApiClient

    private val requestPermissions =
        registerForActivityResult(PermissionController.createRequestPermissionResultContract()) { granted ->
            val statusView = findViewById<TextView>(android.R.id.text1)
            if (granted.containsAll(hc.requiredPermissions)) {
                statusView.text = "Health Connect permissions granted. Periodic sync active."
                SyncWorker.schedule(this)
            } else {
                statusView.text = "Health Connect permissions required to read steps."
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        hc = HealthConnectManager(this)
        api = WellNexaApiClient(this)

        val statusView = TextView(this).apply {
            id = android.R.id.text1
            text = if (hc.isAvailable()) "WellNexa Sync ready. Connect Health Connect to begin." else "Health Connect not available on this device."
            setPadding(48, 64, 48, 32)
        }
        val syncBtn = Button(this).apply {
            text = "Grant Permissions & Sync Now"
            setOnClickListener {
                CoroutineScope(Dispatchers.Main).launch {
                    if (!hc.hasAllPermissions()) {
                        requestPermissions.launch(hc.requiredPermissions)
                        return@launch
                    }
                    val ok = withContext(Dispatchers.IO) {
                        api.registerDevice()
                        val recs = hc.readDailyAggregates(LocalDate.now(), api.getOrCreateDeviceId())
                        if (recs.isNotEmpty()) api.enqueueOffline(recs)
                        api.flushQueue()
                    }
                    statusView.text = if (ok) "Synced today's Health Connect steps to WellNexa." else "Queued offline; will retry when signed in and online."
                }
            }
        }
        val layout = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            addView(statusView)
            addView(syncBtn)
        }
        setContentView(layout)
        SyncWorker.schedule(this)
    }
}
