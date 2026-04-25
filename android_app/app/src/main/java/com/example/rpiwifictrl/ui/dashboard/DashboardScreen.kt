package com.example.rpiwifictrl.ui.dashboard

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.PowerSettingsNew
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.RestartAlt
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Wifi
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.rpiwifictrl.R
import com.example.rpiwifictrl.data.BluetoothSppClient
import com.example.rpiwifictrl.data.model.NetStatus
import com.example.rpiwifictrl.data.model.SystemInfo
import com.example.rpiwifictrl.data.model.WifiStatus

/**
 * 메인 화면 — 4개 카드 (WiFi / 시스템 / 네트워크 / 액션) 를 세로로 표시.
 *
 * 동작:
 * - 진입 시 ViewModel 이 자동 refresh()
 * - "새로고침" 아이콘 또는 카드 영역 새로고침 버튼으로 수동 갱신
 * - "WiFi 관리" 버튼 → WifiManagement 화면으로 navigate
 * - "재부팅" / "종료" → 컨펌 다이얼로그 → Repository.reboot() / shutdown()
 *
 * BluetoothSppClient.State 가 Disconnected 또는 Error 로 전이되면 [onDisconnected] 호출하여
 * NavGraph 가 DeviceSelect 로 빠짐. Reconnecting 상태는 상단에 LinearProgressIndicator 로 표시.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DashboardScreen(
    onNavigateToWifi: () -> Unit,
    onNavigateToSettings: () -> Unit,
    onDisconnected: () -> Unit,
    viewModel: DashboardViewModel = hiltViewModel(),
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val connectionState by viewModel.connectionState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }

    LaunchedEffect(connectionState) {
        if (connectionState == BluetoothSppClient.State.Disconnected ||
            connectionState == BluetoothSppClient.State.Error
        ) {
            onDisconnected()
        }
    }

    LaunchedEffect(uiState.error) {
        uiState.error?.let { msg ->
            snackbarHostState.showSnackbar(msg)
            viewModel.dismissError()
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.dashboard_title)) },
                actions = {
                    IconButton(onClick = { viewModel.refresh() }) {
                        Icon(Icons.Default.Refresh, contentDescription = null)
                    }
                    IconButton(onClick = onNavigateToSettings) {
                        Icon(
                            Icons.Default.Settings,
                            contentDescription = stringResource(R.string.settings_title),
                        )
                    }
                },
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        Box(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize(),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Spacer(Modifier.height(8.dp))

                if (connectionState == BluetoothSppClient.State.Reconnecting ||
                    uiState.isRefreshing
                ) {
                    LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                }

                WifiStatusCard(status = uiState.status, isLoading = uiState.isLoading)
                SystemInfoCard(info = uiState.sysInfo, isLoading = uiState.isLoading)
                NetStatusCard(netStatus = uiState.netStatus, isLoading = uiState.isLoading)
                ActionRow(
                    onWifi = onNavigateToWifi,
                    onReboot = viewModel::showRebootDialog,
                    onShutdown = viewModel::showShutdownDialog,
                    enabled = !uiState.isPerformingAction,
                )

                Spacer(Modifier.height(24.dp))
            }

            if (uiState.isPerformingAction) {
                Box(
                    modifier = Modifier.fillMaxSize(),
                    contentAlignment = Alignment.Center,
                ) {
                    CircularProgressIndicator()
                }
            }
        }
    }

    if (uiState.showRebootDialog) {
        ConfirmDialog(
            title = stringResource(R.string.confirm_reboot_title),
            message = stringResource(R.string.confirm_reboot_message),
            onConfirm = viewModel::confirmReboot,
            onDismiss = viewModel::hideRebootDialog,
        )
    }
    if (uiState.showShutdownDialog) {
        ConfirmDialog(
            title = stringResource(R.string.confirm_shutdown_title),
            message = stringResource(R.string.confirm_shutdown_message),
            onConfirm = viewModel::confirmShutdown,
            onDismiss = viewModel::hideShutdownDialog,
        )
    }
}

@Composable
private fun WifiStatusCard(status: WifiStatus?, isLoading: Boolean) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.primaryContainer,
        ),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Icon(Icons.Default.Wifi, contentDescription = null)
                Text(
                    text = stringResource(R.string.dashboard_wifi_card),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                )
            }
            when {
                isLoading && status == null -> Text(
                    text = stringResource(R.string.common_loading),
                    style = MaterialTheme.typography.bodyMedium,
                )
                status?.connected == true -> {
                    InfoRow(label = "SSID", value = status.ssid ?: "-")
                    val signal = status.signal
                    if (signal != null) {
                        InfoRow(label = "Signal", value = "$signal%")
                        SignalBar(signal)
                    }
                    InfoRow(label = "IP", value = status.ip ?: "-")
                    status.gateway?.let { InfoRow(label = "Gateway", value = it) }
                    status.security?.let { InfoRow(label = "Security", value = it) }
                }
                else -> Text(
                    text = stringResource(R.string.dashboard_disconnected),
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
    }
}

@Composable
private fun SystemInfoCard(info: SystemInfo?, isLoading: Boolean) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Text(
                text = stringResource(R.string.dashboard_system_card),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            when {
                isLoading && info == null -> Text(
                    text = stringResource(R.string.common_loading),
                    style = MaterialTheme.typography.bodyMedium,
                )
                info != null -> {
                    InfoRow(label = "Hostname", value = info.hostname)
                    InfoRow(label = "Model", value = info.model)
                    InfoRow(label = "Kernel", value = info.kernel)
                    InfoRow(label = "CPU Temp", value = "%.1f °C".format(info.cpuTempC))
                    InfoRow(label = "Uptime", value = formatUptime(info.uptimeSeconds))
                }
                else -> Text(
                    text = "-",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
    }
}

@Composable
private fun NetStatusCard(netStatus: NetStatus?, isLoading: Boolean) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Text(
                text = stringResource(R.string.dashboard_network_card),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            when {
                isLoading && netStatus == null -> Text(
                    text = stringResource(R.string.common_loading),
                    style = MaterialTheme.typography.bodyMedium,
                )
                netStatus != null -> {
                    val eth = netStatus.ethernet
                    InfoRow(
                        label = "Ethernet",
                        value = if (eth.connected) {
                            "${eth.ip ?: "-"} (${eth.speedMbps ?: "?"} Mbps)"
                        } else {
                            "Disconnected"
                        },
                    )
                    val bt = netStatus.bluetooth
                    InfoRow(
                        label = "Bluetooth",
                        value = (if (bt.powered) "ON" else "OFF") +
                            (bt.connectedDevice?.let { " — $it" } ?: ""),
                    )
                    InfoRow(label = "WiFi Radio", value = netStatus.wifi.radio.uppercase())
                }
                else -> Text(
                    text = "-",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
    }
}

@Composable
private fun ActionRow(
    onWifi: () -> Unit,
    onReboot: () -> Unit,
    onShutdown: () -> Unit,
    enabled: Boolean,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Button(
            onClick = onWifi,
            enabled = enabled,
            modifier = Modifier.weight(1f),
        ) {
            Icon(Icons.Default.Wifi, contentDescription = null)
            Spacer(Modifier.width(4.dp))
            Text(stringResource(R.string.dashboard_action_wifi))
        }
        OutlinedButton(
            onClick = onReboot,
            enabled = enabled,
            modifier = Modifier.weight(1f),
        ) {
            Icon(Icons.Default.RestartAlt, contentDescription = null)
            Spacer(Modifier.width(4.dp))
            Text(stringResource(R.string.dashboard_action_reboot))
        }
        OutlinedButton(
            onClick = onShutdown,
            enabled = enabled,
            modifier = Modifier.weight(1f),
            colors = ButtonDefaults.outlinedButtonColors(
                contentColor = MaterialTheme.colorScheme.error,
            ),
        ) {
            Icon(Icons.Default.PowerSettingsNew, contentDescription = null)
            Spacer(Modifier.width(4.dp))
            Text(stringResource(R.string.dashboard_action_shutdown))
        }
    }
}

@Composable
private fun ConfirmDialog(
    title: String,
    message: String,
    onConfirm: () -> Unit,
    onDismiss: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = { Text(message) },
        confirmButton = {
            TextButton(onClick = onConfirm) {
                Text(stringResource(R.string.common_ok))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.common_cancel))
            }
        },
    )
}

@Composable
private fun InfoRow(label: String, value: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Text(
            text = value,
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = FontWeight.Medium,
        )
    }
}

@Composable
private fun SignalBar(signal: Int) {
    val ratio = (signal.coerceIn(0, 100)) / 100f
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(6.dp)
            .background(
                color = MaterialTheme.colorScheme.surfaceVariant,
                shape = RoundedCornerShape(3.dp),
            ),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth(ratio)
                .height(6.dp)
                .background(
                    color = signalColor(signal),
                    shape = RoundedCornerShape(3.dp),
                ),
        )
    }
}

private fun signalColor(signal: Int): Color = when {
    signal >= 70 -> Color(0xFF4CAF50)
    signal >= 40 -> Color(0xFFFF9800)
    else -> Color(0xFFF44336)
}

private fun formatUptime(seconds: Long): String {
    val days = seconds / 86400
    val hours = (seconds % 86400) / 3600
    val minutes = (seconds % 3600) / 60
    return when {
        days > 0 -> "${days}d ${hours}h ${minutes}m"
        hours > 0 -> "${hours}h ${minutes}m"
        else -> "${minutes}m"
    }
}
