package com.wellnexa.sync

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.DistanceRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.WeightRecord
import androidx.health.connect.client.request.AggregateRequest
import androidx.health.connect.client.time.TimeRangeFilter
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

data class SyncMetricPayload(
    val idempotencyKey: String,
    val metric: String,
    val value: Double,
    val unit: String,
    val day: String,
    val source: String = "health_connect"
)

class HealthConnectManager(private val context: Context) {

    val requiredPermissions = setOf(
        HealthPermission.getReadPermission(StepsRecord::class),
        HealthPermission.getReadPermission(DistanceRecord::class),
        HealthPermission.getReadPermission(ActiveCaloriesBurnedRecord::class),
        HealthPermission.getReadPermission(SleepSessionRecord::class),
        HealthPermission.getReadPermission(WeightRecord::class)
    )

    fun isAvailable(): Boolean =
        HealthConnectClient.getSdkStatus(context) == HealthConnectClient.SDK_AVAILABLE

    suspend fun hasAllPermissions(): Boolean {
        if (!isAvailable()) return false
        val client = HealthConnectClient.getOrCreate(context)
        val granted = client.permissionController.getGrantedPermissions()
        return granted.containsAll(requiredPermissions)
    }

    suspend fun readDailyAggregates(day: LocalDate, deviceId: String): List<SyncMetricPayload> {
        if (!isAvailable()) return emptyList()
        val client = HealthConnectClient.getOrCreate(context)
        val zone = ZoneId.systemDefault()
        val start: Instant = day.atStartOfDay(zone).toInstant()
        val end: Instant = day.plusDays(1).atStartOfDay(zone).toInstant()
        val result = mutableListOf<SyncMetricPayload>()
        val dayStr = day.toString()

        val agg = client.aggregate(
            AggregateRequest(
                metrics = setOf(
                    StepsRecord.COUNT_TOTAL,
                    DistanceRecord.DISTANCE_TOTAL,
                    ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL
                ),
                timeRangeFilter = TimeRangeFilter.between(start, end)
            )
        )

        agg[StepsRecord.COUNT_TOTAL]?.let { steps ->
            result += SyncMetricPayload(
                idempotencyKey = "$deviceId:steps:$dayStr:$steps",
                metric = "steps",
                value = steps.toDouble(),
                unit = "count",
                day = dayStr
            )
        }
        agg[DistanceRecord.DISTANCE_TOTAL]?.let { dist ->
            result += SyncMetricPayload(
                idempotencyKey = "$deviceId:distance:$dayStr:${dist.inKilometers}",
                metric = "distance",
                value = dist.inKilometers,
                unit = "km",
                day = dayStr
            )
        }
        agg[ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL]?.let { kcal ->
            result += SyncMetricPayload(
                idempotencyKey = "$deviceId:active_calories:$dayStr:${kcal.inKilocalories}",
                metric = "active_calories",
                value = kcal.inKilocalories,
                unit = "kcal",
                day = dayStr
            )
        }
        return result
    }
}
