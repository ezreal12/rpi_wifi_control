package com.example.rpiwifictrl.ui.deviceselect

import android.bluetooth.BluetoothAdapter
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.rpiwifictrl.data.BluetoothSppClient
import com.example.rpiwifictrl.data.WifiControlRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

/**
 * 페어링된 Bluetooth 디바이스 한 항목.
 *
 * @param isLikelyRpi 이름에 "rpi"/"raspberrypi"/"RPi-WiFi-Control" 이 포함되어 RPi 일 가능성이 높은 디바이스.
 *                    UI 에서 강조 표시 + 상단 정렬에 사용.
 */
data class PairedDevice(
    val name: String,
    val address: String,
    val isLikelyRpi: Boolean,
)

/**
 * DeviceSelectScreen 의 UI 상태.
 *
 * @param devices 페어링된 디바이스 목록 (RPi 추정 항목이 상단)
 * @param isLoading 초기 로딩 인디케이터
 * @param isConnecting RFCOMM 연결 시도 중 여부 (true 시 화면 전체 오버레이)
 * @param connectingAddress 현재 연결 시도 중인 디바이스의 MAC 주소 (해당 카드만 progress 표시용)
 * @param error 사용자에게 표시할 에러 메시지 (Snackbar)
 * @param needsPermission BLUETOOTH_CONNECT 권한이 필요한 상태 (Android 12+)
 */
data class DeviceSelectUiState(
    val devices: List<PairedDevice> = emptyList(),
    val isLoading: Boolean = false,
    val isConnecting: Boolean = false,
    val connectingAddress: String? = null,
    val error: String? = null,
    val needsPermission: Boolean = false,
)

/**
 * 페어링된 디바이스 목록 로드 + 선택된 디바이스로의 RFCOMM 연결을 담당.
 *
 * - `BluetoothAdapter` 가 null 이면 BT 미지원 디바이스 → error 표시
 * - SecurityException(권한 미부여) 시 `needsPermission` 플래그 set → UI 가 권한 요청 트리거
 * - 연결 성공 시 `onConnected` 콜백 호출 → NavGraph 가 Dashboard 로 이동
 *
 * `connectionState` 는 BluetoothSppClient 의 상태를 직접 노출하여 화면이 재연결/끊김 등을 관찰 가능.
 */
@HiltViewModel
class DeviceSelectViewModel @Inject constructor(
    private val adapter: BluetoothAdapter?,
    private val repo: WifiControlRepository,
) : ViewModel() {
    private val _uiState = MutableStateFlow(DeviceSelectUiState())
    val uiState: StateFlow<DeviceSelectUiState> = _uiState.asStateFlow()

    val connectionState: StateFlow<BluetoothSppClient.State> = repo.connectionState

    /**
     * 페어링된 디바이스 목록 로드.
     *
     * Android 12+ 에서는 BLUETOOTH_CONNECT 런타임 권한이 필요하므로 호출 측이 사전 체크해야 한다.
     * SecurityException 이 발생하면 `needsPermission = true` 로 set.
     *
     * @SuppressLint: 호출 시점 권한은 UI(`DeviceSelectScreen`)에서 사전 체크하므로 lint 경고 억제.
     */
    @android.annotation.SuppressLint("MissingPermission")
    fun loadPairedDevices() {
        if (adapter == null) {
            _uiState.update { it.copy(error = "Bluetooth가 지원되지 않는 디바이스입니다") }
            return
        }
        try {
            val paired = adapter.bondedDevices.orEmpty().map { device ->
                val name = device.name ?: device.address
                PairedDevice(
                    name = name,
                    address = device.address,
                    isLikelyRpi = name.contains("rpi", ignoreCase = true) ||
                        name.contains("raspberrypi", ignoreCase = true) ||
                        name.contains("RPi-WiFi-Control", ignoreCase = true),
                )
            }.sortedByDescending { it.isLikelyRpi }
            _uiState.update {
                it.copy(devices = paired, isLoading = false, error = null, needsPermission = false)
            }
        } catch (e: SecurityException) {
            _uiState.update {
                it.copy(
                    needsPermission = true,
                    error = null,
                    isLoading = false,
                )
            }
        }
    }

    /**
     * 선택된 디바이스로 RFCOMM 연결 시도.
     *
     * 성공 시 [onConnected] 호출. 실패 시 error 메시지 표시 + isConnecting=false 복귀.
     */
    @android.annotation.SuppressLint("MissingPermission")
    fun connect(address: String, onConnected: () -> Unit) {
        _uiState.update {
            it.copy(isConnecting = true, connectingAddress = address, error = null)
        }
        viewModelScope.launch {
            try {
                repo.connect(address)
                onConnected()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isConnecting = false,
                        connectingAddress = null,
                        error = "연결 실패: ${e.message ?: "알 수 없는 오류"}",
                    )
                }
            }
        }
    }

    fun dismissError() {
        _uiState.update { it.copy(error = null) }
    }

    fun setNeedsPermission(needs: Boolean) {
        _uiState.update { it.copy(needsPermission = needs) }
    }
}
