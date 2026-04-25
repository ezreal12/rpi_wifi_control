package com.example.rpiwifictrl.ui.settings

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Card
import androidx.compose.material3.Divider
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.rpiwifictrl.R

/**
 * 설정 화면.
 *
 * 항목:
 * - 디바이스 별칭 (편집 가능 텍스트)
 * - 자동 재연결 (Switch)
 * - 테마 (Radio: 시스템/라이트/다크)
 * - 언어 (Radio: 시스템/한국어/English)
 * - 앱 정보 (버전 표시)
 * - 연결 해제 (버튼) — 호출 후 [onDisconnected] 콜백으로 NavGraph 가 DeviceSelect 로 이동
 *
 * 사용자 입력은 즉시 DataStore 에 저장 (별도 "저장" 버튼 없음).
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    onBack: () -> Unit,
    onDisconnected: () -> Unit,
    viewModel: SettingsViewModel = hiltViewModel(),
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    var aliasInput by remember(uiState.deviceAlias) {
        mutableStateOf(uiState.deviceAlias)
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.settings_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = null)
                    }
                },
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Spacer(Modifier.height(8.dp))

            // 디바이스 별칭
            SettingCard(title = stringResource(R.string.settings_alias)) {
                OutlinedTextField(
                    value = aliasInput,
                    onValueChange = {
                        aliasInput = it
                        viewModel.setDeviceAlias(it)
                    },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("RPi-WiFi-Control") },
                )
            }

            // 자동 재연결
            SettingCard(title = stringResource(R.string.settings_auto_reconnect)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text(
                        text = if (uiState.autoReconnect) "ON" else "OFF",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    Switch(
                        checked = uiState.autoReconnect,
                        onCheckedChange = viewModel::setAutoReconnect,
                    )
                }
            }

            // 테마
            SettingCard(title = stringResource(R.string.settings_theme)) {
                ThemeOption(
                    label = stringResource(R.string.settings_theme_system),
                    value = "system",
                    selected = uiState.themeMode,
                    onSelect = viewModel::setThemeMode,
                )
                ThemeOption(
                    label = stringResource(R.string.settings_theme_light),
                    value = "light",
                    selected = uiState.themeMode,
                    onSelect = viewModel::setThemeMode,
                )
                ThemeOption(
                    label = stringResource(R.string.settings_theme_dark),
                    value = "dark",
                    selected = uiState.themeMode,
                    onSelect = viewModel::setThemeMode,
                )
            }

            // 언어
            SettingCard(title = stringResource(R.string.settings_language)) {
                LanguageOption(
                    label = stringResource(R.string.settings_theme_system),
                    value = "system",
                    selected = uiState.language,
                    onSelect = viewModel::setLanguage,
                )
                LanguageOption(
                    label = "한국어",
                    value = "ko",
                    selected = uiState.language,
                    onSelect = viewModel::setLanguage,
                )
                LanguageOption(
                    label = "English",
                    value = "en",
                    selected = uiState.language,
                    onSelect = viewModel::setLanguage,
                )
            }

            // 앱 정보
            SettingCard(title = stringResource(R.string.settings_about)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text("Version", style = MaterialTheme.typography.bodyMedium)
                    Text(uiState.appVersion, style = MaterialTheme.typography.bodyMedium)
                }
            }

            // 연결 해제
            OutlinedButton(
                onClick = {
                    viewModel.disconnect()
                    onDisconnected()
                },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(
                    text = "연결 해제",
                    color = MaterialTheme.colorScheme.error,
                )
            }

            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun SettingCard(title: String, content: @Composable () -> Unit) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            content()
        }
    }
}

@Composable
private fun ThemeOption(
    label: String,
    value: String,
    selected: String,
    onSelect: (String) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable { onSelect(value) },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(
            selected = selected == value,
            onClick = { onSelect(value) },
        )
        Text(label, style = MaterialTheme.typography.bodyLarge)
    }
}

@Composable
private fun LanguageOption(
    label: String,
    value: String,
    selected: String,
    onSelect: (String) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable { onSelect(value) },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(
            selected = selected == value,
            onClick = { onSelect(value) },
        )
        Text(label, style = MaterialTheme.typography.bodyLarge)
    }
}
