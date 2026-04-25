package com.example.rpiwifictrl.ui.settings

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.rpiwifictrl.BuildConfig
import com.example.rpiwifictrl.data.WifiControlRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import javax.inject.Inject

/**
 * Application-wide DataStore — 한 인스턴스만 사용 (Context extension).
 *
 * 저장 키:
 * - device_alias: 사용자 입력 디바이스 별칭 (없으면 BT name 그대로)
 * - auto_reconnect: 자동 재연결 on/off
 * - theme_mode: "system" | "light" | "dark"
 * - language: "system" | "ko" | "en"
 */
private val Context.settingsDataStore: DataStore<Preferences> by preferencesDataStore(
    name = "user_settings",
)

private object SettingsKeys {
    val DEVICE_ALIAS = stringPreferencesKey("device_alias")
    val AUTO_RECONNECT = booleanPreferencesKey("auto_reconnect")
    val THEME_MODE = stringPreferencesKey("theme_mode")
    val LANGUAGE = stringPreferencesKey("language")
}

/**
 * SettingsScreen 의 UI 상태 — DataStore 를 즉시 미러링.
 */
data class SettingsUiState(
    val deviceAlias: String = "",
    val autoReconnect: Boolean = true,
    val themeMode: String = "system",
    val language: String = "system",
    val appVersion: String = BuildConfig.VERSION_NAME,
)

/**
 * 설정 화면의 ViewModel.
 *
 * - DataStore Preferences 를 단일 source of truth 로 사용
 * - 사용자 입력은 즉시 저장 (별도 "저장" 버튼 없음)
 * - 연결 해제는 Repository.disconnect() — 호출 후 NavGraph 가 DeviceSelect 로 빠짐 (Dashboard 의 onDisconnected 핸들러 경유)
 */
@HiltViewModel
class SettingsViewModel @Inject constructor(
    @ApplicationContext private val context: Context,
    private val repo: WifiControlRepository,
) : ViewModel() {
    private val store: DataStore<Preferences> = context.settingsDataStore

    val uiState: StateFlow<SettingsUiState> = store.data
        .map { prefs ->
            SettingsUiState(
                deviceAlias = prefs[SettingsKeys.DEVICE_ALIAS] ?: "",
                autoReconnect = prefs[SettingsKeys.AUTO_RECONNECT] ?: true,
                themeMode = prefs[SettingsKeys.THEME_MODE] ?: "system",
                language = prefs[SettingsKeys.LANGUAGE] ?: "system",
                appVersion = BuildConfig.VERSION_NAME,
            )
        }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(5_000),
            initialValue = SettingsUiState(),
        )

    fun setDeviceAlias(alias: String) {
        viewModelScope.launch {
            store.edit { prefs -> prefs[SettingsKeys.DEVICE_ALIAS] = alias }
        }
    }

    fun setAutoReconnect(value: Boolean) {
        viewModelScope.launch {
            store.edit { prefs -> prefs[SettingsKeys.AUTO_RECONNECT] = value }
        }
    }

    fun setThemeMode(mode: String) {
        viewModelScope.launch {
            store.edit { prefs -> prefs[SettingsKeys.THEME_MODE] = mode }
        }
    }

    fun setLanguage(lang: String) {
        viewModelScope.launch {
            store.edit { prefs -> prefs[SettingsKeys.LANGUAGE] = lang }
        }
    }

    fun disconnect() {
        viewModelScope.launch { repo.disconnect() }
    }
}
