package com.example.rpiwifictrl.data.model

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonClassDiscriminator
import kotlinx.serialization.json.JsonElement

/**
 * NDJSON 메시지 모델 (양측 코드의 계약).
 *
 * 통신 규약: design.md §4 참조.
 *
 * - 한 줄(`\n`) = 한 JSON 객체 = 한 메시지
 * - UTF-8, trailing `\n` 필수, 메시지 내부에 raw `\n` 금지(JSON escape 됨).
 *
 * 다형성 직렬화는 `type` 필드를 discriminator 로 사용한다(Json 설정 동기화 필요).
 */
@OptIn(ExperimentalSerializationApi::class)
@Serializable
@JsonClassDiscriminator("type")
sealed class Message

@Serializable
@SerialName("request")
data class Request(
    val id: String,
    val cmd: String,
    val data: JsonElement? = null,
) : Message()

@Serializable
@SerialName("response")
data class Response(
    val id: String,
    val ok: Boolean,
    val data: JsonElement? = null,
    val error: ErrorPayload? = null,
) : Message()

@Serializable
@SerialName("event")
data class Event(
    val cmd: String,
    val data: JsonElement? = null,
) : Message()

@Serializable
data class ErrorPayload(val code: String, val message: String)

// =====================================================================================
// 명령 / 이벤트 / 에러 코드 카탈로그 (design.md §4.3, §4.4, §4.5)
// =====================================================================================

/** 사용자 노출 명령 11개 + heartbeat용 PING. */
object Commands {
    const val STATUS = "STATUS"
    const val SCAN = "SCAN"
    const val CONNECT_NEW = "CONNECT_NEW"
    const val LIST_PROFILES = "LIST_PROFILES"
    const val SWITCH_PROFILE = "SWITCH_PROFILE"
    const val FORGET_PROFILE = "FORGET_PROFILE"
    const val DISCONNECT = "DISCONNECT"
    const val RADIO = "RADIO"
    const val SYS_INFO = "SYS_INFO"
    const val REBOOT = "REBOOT"
    const val SHUTDOWN = "SHUTDOWN"
    const val NET_STATUS = "NET_STATUS"
    const val PING = "PING"
}

/** 서버가 자발적으로 송신하는 이벤트. */
object Events {
    const val WIFI_CONNECTING = "WIFI_CONNECTING"
    const val WIFI_CONNECTED = "WIFI_CONNECTED"
    const val WIFI_DISCONNECTED = "WIFI_DISCONNECTED"
    const val WIFI_RECONNECTED = "WIFI_RECONNECTED"
    const val SIGNAL_CHANGED = "SIGNAL_CHANGED"
    const val BYE = "BYE"
}

/** 서버에서 반환하는 에러 코드. */
object ErrorCodes {
    const val INVALID_REQUEST = "INVALID_REQUEST"
    const val UNKNOWN_COMMAND = "UNKNOWN_COMMAND"
    const val MISSING_FIELD = "MISSING_FIELD"
    const val CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    const val WIFI_AUTH_FAILED = "WIFI_AUTH_FAILED"
    const val WIFI_TIMEOUT = "WIFI_TIMEOUT"
    const val PROFILE_NOT_FOUND = "PROFILE_NOT_FOUND"
    const val BUSY = "BUSY"
    const val PERMISSION_DENIED = "PERMISSION_DENIED"
    const val INTERNAL_ERROR = "INTERNAL_ERROR"
}

/** 명령별 응답 대기 타임아웃(ms). design.md §4.6 + 5초 grace. */
object Timeouts {
    const val FAST_MS = 5_000L + 5_000L
    const val SCAN_MS = 15_000L + 5_000L
    const val CONNECT_MS = 30_000L + 5_000L

    /** Heartbeat 자동 송신 간격(ms). */
    const val HEARTBEAT_INTERVAL_MS = 10_000L
}

// =====================================================================================
// STATUS / SCAN 페이로드 (design.md §4.3.1, §4.3.2)
// =====================================================================================

@Serializable
data class WifiStatus(
    val connected: Boolean,
    val ssid: String? = null,
    val signal: Int? = null,
    val ip: String? = null,
    val gateway: String? = null,
    val security: String? = null,
)

@Serializable
data class WifiNetwork(
    val ssid: String,
    val signal: Int,
    val security: String,
    val known: Boolean,
)

@Serializable
data class WifiNetworksResponse(val networks: List<WifiNetwork>)

// =====================================================================================
// CONNECT_NEW (design.md §4.3.3)
// =====================================================================================

@Serializable
data class ConnectNewRequest(
    val ssid: String,
    val password: String,
    val hidden: Boolean = false,
)

@Serializable
data class ConnectResult(
    val ssid: String,
    val ip: String,
    @SerialName("profile_id") val profileId: String? = null,
)

// =====================================================================================
// LIST_PROFILES / SWITCH_PROFILE / FORGET_PROFILE (design.md §4.3.4-§4.3.6)
// =====================================================================================

@Serializable
data class WifiProfile(
    val id: String,
    val ssid: String,
    val active: Boolean,
    val autoconnect: Boolean,
    @SerialName("last_connected") val lastConnected: String? = null,
)

@Serializable
data class WifiProfilesResponse(val profiles: List<WifiProfile>)

@Serializable
data class ProfileIdRequest(@SerialName("profile_id") val profileId: String)

@Serializable
data class ForgetResult(val deleted: String)

// =====================================================================================
// RADIO (design.md §4.3.8)
// =====================================================================================

@Serializable
data class RadioRequest(val on: Boolean)

@Serializable
data class RadioResponse(val on: Boolean)

// =====================================================================================
// SYS_INFO (design.md §4.3.9)
// =====================================================================================

@Serializable
data class SystemInfo(
    val hostname: String,
    val model: String,
    val os: String,
    val kernel: String,
    @SerialName("cpu_temp_c") val cpuTempC: Float,
    @SerialName("uptime_seconds") val uptimeSeconds: Long,
    @SerialName("mac_wlan0") val macWlan0: String? = null,
    @SerialName("mac_eth0") val macEth0: String? = null,
    @SerialName("service_version") val serviceVersion: String,
)

// =====================================================================================
// NET_STATUS (design.md §4.3.11)
// =====================================================================================

@Serializable
data class EthernetStatus(
    val connected: Boolean,
    @SerialName("interface") val iface: String? = null,
    val ip: String? = null,
    @SerialName("speed_mbps") val speedMbps: Int? = null,
    val duplex: String? = null,
)

@Serializable
data class BluetoothStatus(
    val powered: Boolean,
    val discoverable: Boolean,
    @SerialName("connected_device") val connectedDevice: String? = null,
    val address: String,
    val alias: String? = null,
)

@Serializable
data class WifiRadioStatus(
    /** "on" | "off" */
    val radio: String,
    @SerialName("interface") val iface: String,
)

@Serializable
data class NetStatus(
    val ethernet: EthernetStatus,
    val bluetooth: BluetoothStatus,
    val wifi: WifiRadioStatus,
)

// =====================================================================================
// REBOOT / SHUTDOWN (design.md §4.3.10)
// =====================================================================================

@Serializable
data class ConfirmRequest(val confirm: Boolean = true)

@Serializable
data class DelayResponse(@SerialName("will_execute_in_seconds") val willExecuteInSeconds: Int)

// =====================================================================================
// PING (design.md §4.3.12)
// =====================================================================================

@Serializable
data class PingResponse(
    val pong: Boolean,
    @SerialName("server_time") val serverTime: String,
)

// =====================================================================================
// 이벤트 페이로드 (design.md §4.4)
// =====================================================================================

@Serializable
data class WifiConnectingEvent(val ssid: String)

@Serializable
data class WifiConnectedEvent(val ssid: String, val ip: String)

@Serializable
data class WifiDisconnectedEvent(val ssid: String? = null, val reason: String)

@Serializable
data class WifiReconnectedEvent(val ssid: String)

@Serializable
data class SignalChangedEvent(val signal: Int)

@Serializable
data class ByeEvent(val reason: String)
