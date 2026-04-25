package com.example.rpiwifictrl

import android.app.Application
import dagger.hilt.android.HiltAndroidApp
import timber.log.Timber

/**
 * Application 진입점.
 *
 * - Hilt DI 컨테이너 초기화 (`@HiltAndroidApp`)
 * - Debug 빌드에서 Timber DebugTree 등록
 *
 * Release 빌드에서는 Timber tree를 심지 않으므로 로그가 시스템 logcat에는 출력되지 않는다.
 * 향후 crash reporting 트리(예: Firebase Crashlytics)를 추가하려면 여기서 plant.
 */
@HiltAndroidApp
class App : Application() {
    override fun onCreate() {
        super.onCreate()
        if (BuildConfig.DEBUG) {
            Timber.plant(Timber.DebugTree())
        }
    }
}
