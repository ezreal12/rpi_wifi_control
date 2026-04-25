package com.example.rpiwifictrl.data

import android.Manifest
import androidx.annotation.RequiresPermission
import com.example.rpiwifictrl.data.model.Commands
import com.example.rpiwifictrl.data.model.ConfirmRequest
import com.example.rpiwifictrl.data.model.ConnectNewRequest
import com.example.rpiwifictrl.data.model.ConnectResult
import com.example.rpiwifictrl.data.model.DelayResponse
import com.example.rpiwifictrl.data.model.ErrorPayload
import com.example.rpiwifictrl.data.model.Event
import com.example.rpiwifictrl.data.model.Message
import com.example.rpiwifictrl.data.model.NetStatus
import com.example.rpiwifictrl.data.model.PingResponse
import com.example.rpiwifictrl.data.model.ProfileIdRequest
import com.example.rpiwifictrl.data.model.RadioRequest
import com.example.rpiwifictrl.data.model.RadioResponse
import com.example.rpiwifictrl.data.model.Request
import com.example.rpiwifictrl.data.model.Response
import com.example.rpiwifictrl.data.model.SystemInfo
import com.example.rpiwifictrl.data.model.Timeouts
import com.example.rpiwifictrl.data.model.WifiNetwork
import com.example.rpiwifictrl.data.model.WifiNetworksResponse
import com.example.rpiwifictrl.data.model.WifiProfile
import com.example.rpiwifictrl.data.model.WifiProfilesResponse
import com.example.rpiwifictrl.data.model.WifiStatus
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.encodeToJsonElement
import timber.log.Timber
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

/**
 * RPi WiFi Control 통신 리포지토리.
 *
 * 책임:
 * - [BluetoothSppClient] 위에 NDJSON 기반 Request/Response 매칭 layer.
 * - 서버 자발적 [Event] 들을 [events] SharedFlow 로 브로드캐스트.
 * - 명령별 타임아웃 적용 — design.md §4.6 + 5초 grace.
 * - 10초 간격 자동 [Commands.PING] heartbeat.
 *
 * 사용 패턴:
 * ```
 * repo.connect(address)            // BT 연결
 * val s: WifiStatus = repo.status().getOrThrow()
 * repo.events.collect { event -> ... }  // 서버 이벤트 구독
 * repo.disconnect()                // BT 연결 종료
 * ```
 */
class WifiControlRepository(
    private val client: BluetoothSppClient,
    private val json: Json,
) {
    /** BT 연결 상태 — UI 에서 직접 관찰. */
    val connectionState: StateFlow<BluetoothSppClient.State> = client.state

    /** 서버에서 푸시한 자발적 이벤트(WIFI_CONNECTING 등). */
    private val _events = MutableSharedFlow<Event>(replay = 0, extraBufferCapacity = 32)
    val events: SharedFlow<Event> = _events.asSharedFlow()

    /** id → CompletableDeferred(응답) 매핑. 응답 도착 시 resume. */
    private val inFlight = ConcurrentHashMap<String, CompletableDeferred<Response>>()

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private var receiverJob: Job? = null
    private var heartbeatJob: Job? = null

    /**
     * BT 디바이스에 연결한다. 연결 후 수신 루프와 heartbeat 코루틴을 시작한다.
     */
    @RequiresPermission(Manifest.permission.BLUETOOTH_CONNECT)
    suspend fun connect(deviceAddress: String) {
        client.connect(deviceAddress)
        startReceiver()
        startHeartbeat()
    }

    suspend fun disconnect() {
        heartbeatJob?.cancel()
        heartbeatJob = null
        receiverJob?.cancel()
        receiverJob = null
        // in-flight 요청들 모두 실패 처리
        val pending = inFlight.values.toList()
        inFlight.clear()
        pending.forEach { it.cancel(CancellationException("Disconnected")) }
        client.disconnect()
    }

    // -------------------------------------------------------------------------------------
    // 명령 메서드 (design.md §4.3)
    // -------------------------------------------------------------------------------------

    suspend fun status(): Result<WifiStatus> =
        callFastTyped(Commands.STATUS, data = null)

    suspend fun scan(): Result<List<WifiNetwork>> =
        callTyped<WifiNetworksResponse>(
            cmd = Commands.SCAN,
            data = null,
            timeoutMs = Timeouts.SCAN_MS,
        ).map { it.networks }

    suspend fun connectNew(
        ssid: String,
        password: String,
        hidden: Boolean = false,
    ): Result<ConnectResult> = callTyped(
        cmd = Commands.CONNECT_NEW,
        data = json.encodeToJsonElement(ConnectNewRequest(ssid, password, hidden)),
        timeoutMs = Timeouts.CONNECT_MS,
    )

    suspend fun listProfiles(): Result<List<WifiProfile>> =
        callTyped<WifiProfilesResponse>(
            cmd = Commands.LIST_PROFILES,
            data = null,
            timeoutMs = Timeouts.FAST_MS,
        ).map { it.profiles }

    suspend fun switchProfile(profileId: String): Result<ConnectResult> = callTyped(
        cmd = Commands.SWITCH_PROFILE,
        data = json.encodeToJsonElement(ProfileIdRequest(profileId)),
        timeoutMs = Timeouts.CONNECT_MS,
    )

    suspend fun forgetProfile(profileId: String): Result<Unit> = callRaw(
        cmd = Commands.FORGET_PROFILE,
        data = json.encodeToJsonElement(ProfileIdRequest(profileId)),
        timeoutMs = Timeouts.FAST_MS,
    ).map { /* deleted 필드는 무시 — 호출자는 성공/실패만 알면 됨 */ }

    suspend fun disconnectWifi(): Result<Unit> = callRaw(
        cmd = Commands.DISCONNECT,
        data = null,
        timeoutMs = Timeouts.FAST_MS,
    ).map { }

    suspend fun setRadio(on: Boolean): Result<Boolean> = callTyped<RadioResponse>(
        cmd = Commands.RADIO,
        data = json.encodeToJsonElement(RadioRequest(on)),
        timeoutMs = Timeouts.FAST_MS,
    ).map { it.on }

    suspend fun sysInfo(): Result<SystemInfo> =
        callFastTyped(Commands.SYS_INFO, data = null)

    suspend fun netStatus(): Result<NetStatus> =
        callFastTyped(Commands.NET_STATUS, data = null)

    suspend fun reboot(): Result<DelayResponse> = callTyped(
        cmd = Commands.REBOOT,
        data = json.encodeToJsonElement(ConfirmRequest(confirm = true)),
        timeoutMs = Timeouts.FAST_MS,
    )

    suspend fun shutdown(): Result<DelayResponse> = callTyped(
        cmd = Commands.SHUTDOWN,
        data = json.encodeToJsonElement(ConfirmRequest(confirm = true)),
        timeoutMs = Timeouts.FAST_MS,
    )

    suspend fun ping(): Result<PingResponse> =
        callFastTyped(Commands.PING, data = null)

    // -------------------------------------------------------------------------------------
    // 내부: 송신 + 응답 매칭 + 타임아웃
    // -------------------------------------------------------------------------------------

    /** FAST 타임아웃 + typed 응답 디코딩의 단축형. */
    private suspend inline fun <reified T> callFastTyped(
        cmd: String,
        data: JsonElement?,
    ): Result<T> = callTyped(cmd, data, Timeouts.FAST_MS)

    /** Response.data 를 T 로 deserialize 한다. data 가 null 이면 실패. */
    private suspend inline fun <reified T> callTyped(
        cmd: String,
        data: JsonElement?,
        timeoutMs: Long,
    ): Result<T> = callRaw(cmd, data, timeoutMs).mapCatching { resp ->
        val element = resp.data ?: throw IllegalStateException("Empty data for cmd=$cmd")
        json.decodeFromJsonElement<T>(element)
    }

    /**
     * 한 번의 Request 송신 + 매칭되는 Response 대기.
     *
     * @return 성공 시 [Response] (ok=true 보장), 실패 시 [RemoteCommandException] 등.
     */
    private suspend fun callRaw(
        cmd: String,
        data: JsonElement?,
        timeoutMs: Long,
    ): Result<Response> = runCatching {
        val id = UUID.randomUUID().toString()
        val request = Request(id = id, cmd = cmd, data = data)
        val deferred = CompletableDeferred<Response>()
        inFlight[id] = deferred
        try {
            val line = json.encodeToString<Message>(request)
            val sendResult = client.send(line)
            sendResult.getOrThrow()

            val response = withTimeout(timeoutMs) { deferred.await() }
            if (!response.ok) {
                val err = response.error ?: ErrorPayload("INTERNAL_ERROR", "Unknown error")
                throw RemoteCommandException(err.code, err.message)
            }
            response
        } catch (te: TimeoutCancellationException) {
            throw RemoteCommandException(
                code = "TIMEOUT",
                errorMessage = "Command $cmd timed out after ${timeoutMs}ms",
            )
        } finally {
            inFlight.remove(id)
        }
    }

    // -------------------------------------------------------------------------------------
    // 내부: 수신 루프 + heartbeat
    // -------------------------------------------------------------------------------------

    private fun startReceiver() {
        receiverJob?.cancel()
        receiverJob = scope.launch {
            client.incoming.collect { line ->
                handleIncomingLine(line)
            }
        }
    }

    private suspend fun handleIncomingLine(line: String) {
        val message = runCatching {
            json.decodeFromString<Message>(line)
        }.getOrElse {
            Timber.w(it, "Failed to decode incoming line: %s", line)
            return
        }
        when (message) {
            is Response -> {
                val deferred = inFlight.remove(message.id)
                if (deferred == null) {
                    Timber.w("Unmatched response id=%s — possibly timed out", message.id)
                } else {
                    deferred.complete(message)
                }
            }
            is Event -> {
                _events.emit(message)
            }
            is Request -> {
                // 서버가 클라이언트에 Request 보내는 케이스는 프로토콜에 없음 — 무시 + 경고
                Timber.w("Unexpected Request from server: cmd=%s", message.cmd)
            }
        }
    }

    /** 10초마다 PING 자동 송신 — 끊김 빠른 감지 + keepalive. */
    private fun startHeartbeat() {
        heartbeatJob?.cancel()
        heartbeatJob = scope.launch {
            while (isActive) {
                delay(Timeouts.HEARTBEAT_INTERVAL_MS)
                if (connectionState.value == BluetoothSppClient.State.Connected) {
                    val r = ping()
                    if (r.isFailure) {
                        Timber.d("Heartbeat ping failed — relying on socket reader for reconnect")
                    }
                }
            }
        }
    }

    /** 테스트/Cleanup 용. */
    fun cleanup() {
        scope.cancel()
        client.shutdown()
    }
}

/**
 * 원격 RPi 가 ok=false 응답을 보냈거나 타임아웃이 발생했을 때 throw 되는 예외.
 *
 * @property code design.md §4.5 의 에러 코드 또는 "TIMEOUT"
 * @property errorMessage 사용자에게 표시 가능한 메시지
 */
class RemoteCommandException(
    val code: String,
    val errorMessage: String,
) : RuntimeException("[$code] $errorMessage")
