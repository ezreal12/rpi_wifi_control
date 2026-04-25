package com.example.rpiwifictrl.ui.dashboard

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.rpiwifictrl.data.BluetoothSppClient
import com.example.rpiwifictrl.data.WifiControlRepository
import com.example.rpiwifictrl.data.model.Events
import com.example.rpiwifictrl.data.model.NetStatus
import com.example.rpiwifictrl.data.model.SystemInfo
import com.example.rpiwifictrl.data.model.WifiStatus
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

/**
 * Dashboard 의 UI 상태.
 *
 * @param status 현재 WiFi 연결 정보 (STATUS 명령 응답)
 * @param sysInfo 시스템 정보 (SYS_INFO 명령 응답)
 * @param netStatus 이더넷/Bluetooth/WiFi 라디오 상태 (NET_STATUS 명령 응답)
 * @param isLoading 최초 로드 인디케이터
 * @param isRefreshing pull-to-refresh 인디케이터
 * @param isPerformingAction 재부팅/종료 등 작업 중 — 액션 버튼 비활성화 + 인디케이터
 * @param error Snackbar 표시용 에러 메시지 (1회 소비)
 * @param showRebootDialog 재부팅 컨펌 다이얼로그 표시 여부
 * @param showShutdownDialog 종료 컨펌 다이얼로그 표시 여부
 */
data class DashboardUiState(
    val status: WifiStatus? = null,
    val sysInfo: SystemInfo? = null,
    val netStatus: NetStatus? = null,
    val isLoading: Boolean = false,
    val isRefreshing: Boolean = false,
    val isPerformingAction: Boolean = false,
    val error: String? = null,
    val showRebootDialog: Boolean = false,
    val showShutdownDialog: Boolean = false,
)

/**
 * Dashboard 화면의 ViewModel.
 *
 * - 초기 진입 시 STATUS / SYS_INFO / NET_STATUS 를 병렬로 호출하여 카드 채우기
 * - 서버 푸시 이벤트(WIFI_CONNECTED 등) 수신 시 자동으로 STATUS 재조회
 * - 재부팅/종료는 confirmation 다이얼로그를 거쳐 호출
 * - BluetoothSppClient.State 를 그대로 노출하여 화면이 끊김/재연결 표시 가능
 */
@HiltViewModel
class DashboardViewModel @Inject constructor(
    private val repo: WifiControlRepository,
) : ViewModel() {
    private val _uiState = MutableStateFlow(DashboardUiState(isLoading = true))
    val uiState: StateFlow<DashboardUiState> = _uiState.asStateFlow()

    val connectionState: StateFlow<BluetoothSppClient.State> = repo.connectionState

    init {
        // 서버 이벤트 수신 시 자동 새로고침. WIFI 관련 이벤트만 STATUS 갱신.
        viewModelScope.launch {
            repo.events.collect { event ->
                if (event.cmd in WIFI_CHANGE_EVENTS) {
                    refresh()
                }
            }
        }
        refresh()
    }

    /**
     * STATUS / SYS_INFO / NET_STATUS 를 순차 호출 (RPi 서버는 직렬 큐이므로 순차가 자연).
     *
     * 한 호출이 실패해도 나머지는 시도하며, 마지막에 실패 메시지 중 첫 번째를 error 로 표시.
     */
    fun refresh() {
        _uiState.update { it.copy(isRefreshing = true, error = null) }
        viewModelScope.launch {
            val statusResult = repo.status()
            val sysInfoResult = repo.sysInfo()
            val netResult = repo.netStatus()
            _uiState.update {
                it.copy(
                    status = statusResult.getOrNull() ?: it.status,
                    sysInfo = sysInfoResult.getOrNull() ?: it.sysInfo,
                    netStatus = netResult.getOrNull() ?: it.netStatus,
                    isLoading = false,
                    isRefreshing = false,
                    error = listOfNotNull(
                        statusResult.exceptionOrNull()?.localizedMessage,
                        sysInfoResult.exceptionOrNull()?.localizedMessage,
                        netResult.exceptionOrNull()?.localizedMessage,
                    ).firstOrNull(),
                )
            }
        }
    }

    fun showRebootDialog() = _uiState.update { it.copy(showRebootDialog = true) }
    fun hideRebootDialog() = _uiState.update { it.copy(showRebootDialog = false) }
    fun showShutdownDialog() = _uiState.update { it.copy(showShutdownDialog = true) }
    fun hideShutdownDialog() = _uiState.update { it.copy(showShutdownDialog = false) }

    fun confirmReboot() {
        _uiState.update { it.copy(isPerformingAction = true, showRebootDialog = false) }
        viewModelScope.launch {
            val result = repo.reboot()
            _uiState.update {
                it.copy(
                    isPerformingAction = false,
                    error = result.exceptionOrNull()?.localizedMessage,
                )
            }
        }
    }

    fun confirmShutdown() {
        _uiState.update { it.copy(isPerformingAction = true, showShutdownDialog = false) }
        viewModelScope.launch {
            val result = repo.shutdown()
            _uiState.update {
                it.copy(
                    isPerformingAction = false,
                    error = result.exceptionOrNull()?.localizedMessage,
                )
            }
        }
    }

    fun disconnect() {
        viewModelScope.launch { repo.disconnect() }
    }

    fun dismissError() {
        _uiState.update { it.copy(error = null) }
    }

    private companion object {
        // design.md §4.4 - WiFi 상태 변화 이벤트 (이벤트 수신 시 자동 새로고침 트리거).
        val WIFI_CHANGE_EVENTS = setOf(
            Events.WIFI_CONNECTING,
            Events.WIFI_CONNECTED,
            Events.WIFI_DISCONNECTED,
            Events.WIFI_RECONNECTED,
        )
    }
}
