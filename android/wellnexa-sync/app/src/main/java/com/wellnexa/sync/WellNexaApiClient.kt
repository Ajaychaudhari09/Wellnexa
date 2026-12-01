package com.wellnexa.sync

import android.content.Context
import android.os.Build
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID
import java.util.concurrent.TimeUnit

class WellNexaApiClient(context: Context) {
    private val masterKey = MasterKey.Builder(context)
        .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
        .build()

    private val prefs = EncryptedSharedPreferences.create(
        context,
        "wellnexa_sync_secure_prefs",
        masterKey,
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
    )

    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .build()

    private val jsonMedia = "application/json; charset=utf-8".toMediaType()

    var baseUrl: String
        get() = prefs.getString("base_url", "https://wellnexa.onrender.com") ?: "https://wellnexa.onrender.com"
        set(value) = prefs.edit().putString("base_url", value.trimEnd('/')).apply()

    fun getOrCreateDeviceId(): String {
        val existing = prefs.getString("device_id", null)
        if (existing != null) return existing
        val created = "android-" + UUID.randomUUID().toString().replace("-", "").take(16)
        prefs.edit().putString("device_id", created).apply()
        return created
    }

    fun saveSessionCookie(cookieHeader: String) {
        prefs.edit().putString("session_cookie", cookieHeader).apply()
    }

    fun enqueueOffline(records: List<SyncMetricPayload>) {
        val existing = JSONArray(prefs.getString("offline_queue", "[]"))
        for (r in records) {
            existing.put(JSONObject().apply {
                put("idempotency_key", r.idempotencyKey)
                put("device_id", getOrCreateDeviceId())
                put("source", r.source)
                put("metric", r.metric)
                put("value", r.value)
                put("unit", r.unit)
                put("day", r.day)
            })
        }
        prefs.edit().putString("offline_queue", existing.toString()).apply()
    }

    fun registerDevice(): Boolean {
        val cookie = prefs.getString("session_cookie", null) ?: return false
        val body = JSONObject().apply {
            put("device_id", getOrCreateDeviceId())
            put("device_name", "${Build.MANUFACTURER} ${Build.MODEL}")
            put("platform", "android")
            put("os_version", "Android ${Build.VERSION.RELEASE}")
            put("app_version", "1.0.0")
        }
        val req = Request.Builder()
            .url("$baseUrl/api/health/devices")
            .header("Cookie", cookie)
            .header("X-WellNexa-Request", "1")
            .post(body.toString().toRequestBody(jsonMedia))
            .build()
        client.newCall(req).execute().use { resp ->
            return resp.isSuccessful
        }
    }

    fun flushQueue(): Boolean {
        val cookie = prefs.getString("session_cookie", null) ?: return false
        val queue = JSONArray(prefs.getString("offline_queue", "[]"))
        if (queue.length() == 0) return true
        val payload = JSONObject().put("records", queue)
        val req = Request.Builder()
            .url("$baseUrl/api/health/sync/fitness")
            .header("Cookie", cookie)
            .header("X-WellNexa-Request", "1")
            .post(payload.toString().toRequestBody(jsonMedia))
            .build()
        client.newCall(req).execute().use { resp ->
            if (resp.isSuccessful) {
                prefs.edit().putString("offline_queue", "[]").apply()
                prefs.edit().putLong("last_sync_ms", System.currentTimeMillis()).apply()
                return true
            }
            return false
        }
    }

    fun disconnect() {
        prefs.edit().remove("session_cookie").remove("offline_queue").apply()
    }
}
