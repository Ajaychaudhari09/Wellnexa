# WellNexa Sync — Android Companion App Guide

## Overview
`android/wellnexa-sync/` is a lightweight Kotlin companion app for Android (API 28+) that reads aggregated step counts, distance, active calories, sleep, and weight from **Android Health Connect** and synchronizes them securely to the WellNexa backend.

## Architecture & Security
- **Health Connect SDK (`androidx.health.connect:connect-client`):** Uses `AggregateRequest` (`StepsRecord.COUNT_TOTAL`, `DistanceRecord.DISTANCE_TOTAL`, `ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL`) to avoid double-counting across multiple fitness apps.
- **Background Sync (`WorkManager`):** `SyncWorker` runs periodically (`15 min` minimum interval, `NetworkType.CONNECTED`, exponential backoff). Android battery optimization may delay exact intervals.
- **Secure Storage:** `WellNexaApiClient` stores device IDs, session cookies, and the offline retry queue in `EncryptedSharedPreferences` (`AES256_GCM`).
- **Backend Deduplication:** `POST /api/health/sync/fitness` enforces device authorization (`POST /api/health/devices`), rejects future dates, deduplicates by `idempotency_key`, and **updates** existing daily aggregates per `(day, metric, source)` rather than summing repeated syncs.

## Build Instructions (Local Android Studio / Gradle)
1. Open `android/wellnexa-sync/` in Android Studio Ladybug+ (JDK 17, Android SDK 35).
2. Run `./gradlew assembleDebug` to generate `app/build/outputs/apk/debug/app-debug.apk`.
3. Install on a Health Connect-supported Android device, sign in to your WellNexa account, grant Health Connect permissions, and tap **Grant Permissions & Sync Now**.
