package com.example.rpiwifictrl.ui.wifi

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.LockOpen
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Wifi
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.AssistChipDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.rpiwifictrl.R
import com.example.rpiwifictrl.data.model.WifiNetwork
import com.example.rpiwifictrl.data.model.WifiProfile

/**
 * WiFi 관리 화면.
 *
 * 두 탭:
 * - 저장된 프로필: WiFi 프로필 목록. active 카드는 강조. 카드 우측 [전환] / [삭제] 버튼.
 * - 주변 네트워크: SCAN 결과. 카드 클릭 시 비밀번호 다이얼로그 → CONNECT_NEW.
 *
 * 추가 기능:
 * - 상단 새로고침 버튼 (현재 탭 기준)
 * - 주변 네트워크 탭 하단 "숨겨진 네트워크 추가" 버튼 → SSID + 비밀번호 다이얼로그
 * - WIFI_CONNECTING 등 서버 이벤트 statusMessage 인라인 표시
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WifiManagementScreen(
    onBack: () -> Unit,
    viewModel: WifiManagementViewModel = hiltViewModel(),
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }

    LaunchedEffect(uiState.error) {
        uiState.error?.let { msg ->
            snackbarHostState.showSnackbar(msg)
            viewModel.dismissError()
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.wifi_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = null)
                    }
                },
                actions = {
                    IconButton(onClick = {
                        if (uiState.tab == WifiManagementUiState.Tab.Profiles) {
                            viewModel.refreshProfiles()
                        } else {
                            viewModel.refreshScan()
                        }
                    }) {
                        Icon(Icons.Default.Refresh, contentDescription = null)
                    }
                },
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        Column(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize(),
        ) {
            TabRow(selectedTabIndex = uiState.tab.ordinal) {
                Tab(
                    selected = uiState.tab == WifiManagementUiState.Tab.Profiles,
                    onClick = { viewModel.selectTab(WifiManagementUiState.Tab.Profiles) },
                    text = { Text(stringResource(R.string.wifi_tab_profiles)) },
                )
                Tab(
                    selected = uiState.tab == WifiManagementUiState.Tab.Scan,
                    onClick = { viewModel.selectTab(WifiManagementUiState.Tab.Scan) },
                    text = { Text(stringResource(R.string.wifi_tab_scan)) },
                )
            }

            uiState.statusMessage?.let { msg ->
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(MaterialTheme.colorScheme.tertiaryContainer)
                        .padding(horizontal = 16.dp, vertical = 8.dp),
                ) {
                    Text(
                        text = msg,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onTertiaryContainer,
                    )
                }
            }

            if (uiState.isConnecting || uiState.isLoadingProfiles || uiState.isScanning) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }

            when (uiState.tab) {
                WifiManagementUiState.Tab.Profiles -> ProfileTab(
                    profiles = uiState.profiles,
                    connectingTarget = uiState.connectingTarget,
                    onSwitch = viewModel::switchTo,
                    onForget = viewModel::showForgetDialog,
                )
                WifiManagementUiState.Tab.Scan -> ScanTab(
                    networks = uiState.networks,
                    connectingTarget = uiState.connectingTarget,
                    onConnect = viewModel::showConnectDialog,
                    onAddHidden = viewModel::showAddHiddenDialog,
                )
            }
        }
    }

    uiState.showConnectDialog?.let { network ->
        PasswordDialog(
            ssid = network.ssid,
            secured = network.security.isNotBlank() && !network.security.equals("OPEN", true),
            onConfirm = { password ->
                viewModel.connectNew(network.ssid, password, hidden = false)
            },
            onDismiss = viewModel::hideConnectDialog,
        )
    }

    if (uiState.showAddHiddenDialog) {
        AddHiddenDialog(
            onConfirm = { ssid, password ->
                viewModel.connectNew(ssid, password, hidden = true)
            },
            onDismiss = viewModel::hideAddHiddenDialog,
        )
    }

    uiState.showForgetDialog?.let { profile ->
        AlertDialog(
            onDismissRequest = viewModel::hideForgetDialog,
            title = { Text(stringResource(R.string.confirm_forget_title)) },
            text = {
                Text(stringResource(R.string.confirm_forget_message, profile.ssid))
            },
            confirmButton = {
                TextButton(onClick = viewModel::confirmForget) {
                    Text(stringResource(R.string.common_ok))
                }
            },
            dismissButton = {
                TextButton(onClick = viewModel::hideForgetDialog) {
                    Text(stringResource(R.string.common_cancel))
                }
            },
        )
    }
}

@Composable
private fun ProfileTab(
    profiles: List<WifiProfile>,
    connectingTarget: String?,
    onSwitch: (WifiProfile) -> Unit,
    onForget: (WifiProfile) -> Unit,
) {
    if (profiles.isEmpty()) {
        Box(
            modifier = Modifier.fillMaxSize(),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = "-",
                style = MaterialTheme.typography.bodyMedium,
            )
        }
        return
    }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        items(profiles, key = { it.id }) { profile ->
            ProfileCard(
                profile = profile,
                isConnecting = connectingTarget == profile.ssid,
                onSwitch = { onSwitch(profile) },
                onForget = { onForget(profile) },
            )
        }
    }
}

@Composable
private fun ProfileCard(
    profile: WifiProfile,
    isConnecting: Boolean,
    onSwitch: () -> Unit,
    onForget: () -> Unit,
) {
    val containerColor = if (profile.active) {
        MaterialTheme.colorScheme.primaryContainer
    } else {
        MaterialTheme.colorScheme.surfaceVariant
    }
    Card(
        colors = CardDefaults.cardColors(containerColor = containerColor),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Default.Wifi, contentDescription = null)
                Spacer(Modifier.width(8.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = profile.ssid,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold,
                    )
                    if (profile.active) {
                        AssistChip(
                            onClick = {},
                            label = { Text("ACTIVE") },
                            colors = AssistChipDefaults.assistChipColors(
                                containerColor = MaterialTheme.colorScheme.primary,
                                labelColor = MaterialTheme.colorScheme.onPrimary,
                            ),
                        )
                    }
                }
                if (isConnecting) {
                    CircularProgressIndicator(
                        modifier = Modifier.height(20.dp),
                        strokeWidth = 2.dp,
                    )
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (!profile.active) {
                    Button(onClick = onSwitch, modifier = Modifier.weight(1f)) {
                        Text(stringResource(R.string.wifi_action_switch))
                    }
                }
                OutlinedButton(
                    onClick = onForget,
                    modifier = Modifier.weight(1f),
                ) {
                    Text(
                        text = stringResource(R.string.wifi_action_forget),
                        color = MaterialTheme.colorScheme.error,
                    )
                }
            }
        }
    }
}

@Composable
private fun ScanTab(
    networks: List<WifiNetwork>,
    connectingTarget: String?,
    onConnect: (WifiNetwork) -> Unit,
    onAddHidden: () -> Unit,
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        items(networks, key = { it.ssid + it.security }) { network ->
            NetworkCard(
                network = network,
                isConnecting = connectingTarget == network.ssid,
                onClick = { onConnect(network) },
            )
        }
        item {
            Spacer(Modifier.height(8.dp))
            OutlinedButton(
                onClick = onAddHidden,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(stringResource(R.string.wifi_add_hidden))
            }
        }
    }
}

@Composable
private fun NetworkCard(
    network: WifiNetwork,
    isConnecting: Boolean,
    onClick: () -> Unit,
) {
    val secured = network.security.isNotBlank() && !network.security.equals("OPEN", true)
    val containerColor = if (network.known) {
        MaterialTheme.colorScheme.secondaryContainer
    } else {
        MaterialTheme.colorScheme.surfaceVariant
    }
    Card(
        onClick = onClick,
        enabled = !isConnecting,
        colors = CardDefaults.cardColors(containerColor = containerColor),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = if (secured) Icons.Default.Lock else Icons.Default.LockOpen,
                contentDescription = null,
            )
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = network.ssid,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = if (network.known) FontWeight.Bold else FontWeight.Normal,
                )
                Text(
                    text = "${network.security} • ${network.signal}%",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                SignalBar(network.signal)
            }
            if (isConnecting) {
                CircularProgressIndicator(
                    modifier = Modifier.padding(start = 8.dp).height(20.dp),
                    strokeWidth = 2.dp,
                )
            }
        }
    }
}

@Composable
private fun SignalBar(signal: Int) {
    val ratio = signal.coerceIn(0, 100) / 100f
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(4.dp)
            .padding(top = 4.dp)
            .background(
                color = MaterialTheme.colorScheme.surface.copy(alpha = 0.3f),
                shape = RoundedCornerShape(2.dp),
            ),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth(ratio)
                .height(4.dp)
                .background(
                    color = signalColor(signal),
                    shape = RoundedCornerShape(2.dp),
                ),
        )
    }
}

private fun signalColor(signal: Int): Color = when {
    signal >= 70 -> Color(0xFF4CAF50)
    signal >= 40 -> Color(0xFFFF9800)
    else -> Color(0xFFF44336)
}

@Composable
private fun PasswordDialog(
    ssid: String,
    secured: Boolean,
    onConfirm: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    var password by rememberSaveable { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.wifi_connect_dialog_title, ssid)) },
        text = {
            if (secured) {
                OutlinedTextField(
                    value = password,
                    onValueChange = { password = it },
                    label = { Text(stringResource(R.string.wifi_password_hint)) },
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                    singleLine = true,
                )
            } else {
                Text("Open network — no password required")
            }
        },
        confirmButton = {
            TextButton(
                onClick = { onConfirm(password) },
                enabled = !secured || password.isNotEmpty(),
            ) {
                Text(stringResource(R.string.wifi_action_connect))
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
private fun AddHiddenDialog(
    onConfirm: (ssid: String, password: String) -> Unit,
    onDismiss: () -> Unit,
) {
    var ssid by rememberSaveable { mutableStateOf("") }
    var password by rememberSaveable { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.wifi_add_hidden)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = ssid,
                    onValueChange = { ssid = it },
                    label = { Text("SSID") },
                    singleLine = true,
                )
                OutlinedTextField(
                    value = password,
                    onValueChange = { password = it },
                    label = { Text(stringResource(R.string.wifi_password_hint)) },
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                    singleLine = true,
                )
            }
        },
        confirmButton = {
            TextButton(
                onClick = { onConfirm(ssid, password) },
                enabled = ssid.isNotEmpty(),
            ) {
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
