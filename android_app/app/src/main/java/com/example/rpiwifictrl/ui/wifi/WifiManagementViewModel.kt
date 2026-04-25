package com.example.rpiwifictrl.ui.wifi

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.rpiwifictrl.data.WifiControlRepository
import com.example.rpiwifictrl.data.model.Events
import com.example.rpiwifictrl.data.model.WifiNetwork
import com.example.rpiwifictrl.data.model.WifiProfile
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

/**
 * WifiManagement 화면의 UI 상태.
 *
 * 두 탭(저장된 프로필 / 주변 네트워크)을 모두 한 ViewModel 에서 관리한다.
 *
 * @param tab 현재 활성 탭
 * @param profiles LIST_PROFILES 결과 — 저장된 WiFi 프로필 (active=true 가 현재 연결됨)
 * @param networks SCAN 결과 — 주변에서 감지된 네트워크
 * @param connectingTarget 현재 CONNECT_NEW / SWITCH_PROFILE 진행 중인 SSID (인라인 인디케이터용)
 * @param showConnectDialog non-null 이면 비밀번호 입력 다이얼로그 표시
 * @param showAddHiddenDialog 숨겨진 네트워크 추가 다이얼로그
 * @param showForgetDialog non-null 이면 프로필 삭제 컨펌 다이얼로그
 * @param statusMessage 서버 푸시 이벤트 ("WIFI_CONNECTING" 등) 의 인라인 메시지
 */
data class WifiManagementUiState(
    val tab: Tab = Tab.Profiles,
    val profiles: List<WifiProfile> = emptyList(),
    val networks: List<WifiNetwork> = emptyList(),
    val isLoadingProfiles: Boolean = false,
    val isScanning: Boolean = false,
    val isConnecting: Boolean = false,
    val connectingTarget: String? = null,
    val showConnectDialog: WifiNetwork? = null,
    val showAddHiddenDialog: Boolean = false,
    val showForgetDialog: WifiProfile? = null,
    val error: String? = null,
    val statusMessage: String? = null,
) {
    enum class Tab { Profiles, Scan }
}

/**
 * WifiManagement 의 ViewModel.
 *
 * 진입 시 LIST_PROFILES + SCAN 모두 호출하여 양 탭 모두 즉시 사용 가능.
 * 사용자가 SCAN 탭에서 네트워크 카드를 누르면 비밀번호 다이얼로그를 열고,
 * 입력 후 CONNECT_NEW. 진행 중에는 서버가 보내는 WIFI_CONNECTING 이벤트를 받아 statusMessage 업데이트.
 */
@HiltViewModel
class WifiManagementViewModel @Inject constructor(
    private val repo: WifiControlRepository,
) : ViewModel() {
    private val _uiState = MutableStateFlow(WifiManagementUiState())
    val uiState: StateFlow<WifiManagementUiState> = _uiState.asStateFlow()

    init {
        // 서버 이벤트 구독 — WIFI_CONNECTING / WIFI_CONNECTED 등을 인라인 표시.
        viewModelScope.launch {
            repo.events.collect { event ->
                when (event.cmd) {
                    Events.WIFI_CONNECTING -> {
                        val ssid = (event.data as? JsonObject)?.get("ssid")
                            ?.jsonPrimitive?.contentOrNull
                        _uiState.update {
                            it.copy(statusMessage = ssid?.let { s -> "$s 에 연결 중..." })
                        }
                    }
                    Events.WIFI_CONNECTED,
                    Events.WIFI_DISCONNECTED,
                    Events.WIFI_RECONNECTED -> {
                        _uiState.update { it.copy(statusMessage = null) }
                        refreshProfiles()
                    }
                }
            }
        }
        refreshProfiles()
        refreshScan()
    }

    fun selectTab(tab: WifiManagementUiState.Tab) {
        _uiState.update { it.copy(tab = tab) }
        if (tab == WifiManagementUiState.Tab.Scan && _uiState.value.networks.isEmpty()) {
            refreshScan()
        }
    }

    fun refreshProfiles() {
        _uiState.update { it.copy(isLoadingProfiles = true, error = null) }
        viewModelScope.launch {
            val result = repo.listProfiles()
            _uiState.update {
                it.copy(
                    profiles = result.getOrNull() ?: it.profiles,
                    isLoadingProfiles = false,
                    error = result.exceptionOrNull()?.localizedMessage,
                )
            }
        }
    }

    fun refreshScan() {
        _uiState.update { it.copy(isScanning = true, error = null) }
        viewModelScope.launch {
            val result = repo.scan()
            _uiState.update {
                it.copy(
                    networks = result.getOrNull() ?: it.networks,
                    isScanning = false,
                    error = result.exceptionOrNull()?.localizedMessage,
                )
            }
        }
    }

    fun showConnectDialog(network: WifiNetwork) {
        _uiState.update { it.copy(showConnectDialog = network) }
    }

    fun hideConnectDialog() {
        _uiState.update { it.copy(showConnectDialog = null) }
    }

    fun showAddHiddenDialog() {
        _uiState.update { it.copy(showAddHiddenDialog = true) }
    }

    fun hideAddHiddenDialog() {
        _uiState.update { it.copy(showAddHiddenDialog = false) }
    }

    fun showForgetDialog(profile: WifiProfile) {
        _uiState.update { it.copy(showForgetDialog = profile) }
    }

    fun hideForgetDialog() {
        _uiState.update { it.copy(showForgetDialog = null) }
    }

    /**
     * 새 네트워크 연결 (CONNECT_NEW). 다이얼로그 확인 시 호출.
     */
    fun connectNew(ssid: String, password: String, hidden: Boolean = false) {
        _uiState.update {
            it.copy(
                isConnecting = true,
                connectingTarget = ssid,
                showConnectDialog = null,
                showAddHiddenDialog = false,
                error = null,
            )
        }
        viewModelScope.launch {
            val result = repo.connectNew(ssid, password, hidden)
            _uiState.update {
                it.copy(
                    isConnecting = false,
                    connectingTarget = null,
                    error = result.exceptionOrNull()?.localizedMessage,
                )
            }
            if (result.isSuccess) {
                refreshProfiles()
            }
        }
    }

    /**
     * 저장된 프로필로 전환 (SWITCH_PROFILE).
     */
    fun switchTo(profile: WifiProfile) {
        _uiState.update {
            it.copy(isConnecting = true, connectingTarget = profile.ssid, error = null)
        }
        viewModelScope.launch {
            val result = repo.switchProfile(profile.id)
            _uiState.update {
                it.copy(
                    isConnecting = false,
                    connectingTarget = null,
                    error = result.exceptionOrNull()?.localizedMessage,
                )
            }
            if (result.isSuccess) {
                refreshProfiles()
            }
        }
    }

    /**
     * 프로필 삭제 (FORGET_PROFILE). 컨펌 다이얼로그 후 호출.
     */
    fun confirmForget() {
        val profile = _uiState.value.showForgetDialog ?: return
        _uiState.update { it.copy(showForgetDialog = null, error = null) }
        viewModelScope.launch {
            val result = repo.forgetProfile(profile.id)
            _uiState.update {
                it.copy(error = result.exceptionOrNull()?.localizedMessage)
            }
            if (result.isSuccess) {
                refreshProfiles()
            }
        }
    }

    fun dismissError() {
        _uiState.update { it.copy(error = null) }
    }
}
