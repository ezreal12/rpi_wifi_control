package com.example.rpiwifictrl.data

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothSocket
import android.os.Build
import androidx.annotation.RequiresPermission
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import timber.log.Timber
import java.io.BufferedReader
import java.io.IOException
import java.io.InputStreamReader
import java.io.OutputStream
import java.util.UUID

/**
 * Bluetooth Classic SPP/RFCOMM 클라이언트.
 *
 * 책임:
 * - 단일 RFCOMM 소켓 연결/해제
 * - NDJSON 라인 송신(`send`) 및 수신([incoming] SharedFlow)
 * - 끊김 감지 시 exponential backoff 자동 재연결 (1s, 2s, 4s, 8s, 16s, 32s, 60s, 60s, ...)
 * - 사용자가 [disconnect] 호출 시 재연결 중단
 *
 * 스레딩:
 * - 모든 I/O 는 [ioDispatcher] 에서 수행 (기본 `Dispatchers.IO`)
 * - StateFlow / SharedFlow 는 어느 스레드에서든 안전하게 수집 가능
 *
 * 권한:
 * - Android 12+ (API 31+) 에서는 [Manifest.permission.BLUETOOTH_CONNECT] 런타임 권한 필요.
 *   미허용 시 `connect()` 가 [SecurityException] 을 throw 하므로 호출 측에서 권한 요청 후 재시도해야 한다.
 *
 * Note on AGP `@RequiresPermission` lint:
 *   여기서는 `@SuppressLint("MissingPermission")` 를 사용하여 lint 경고를 억제하는 대신,
 *   실제 호출 메서드에 `@RequiresPermission(BLUETOOTH_CONNECT)` 를 붙여 호출 측이 권한 체크를 하도록 강제한다.
 */
class BluetoothSppClient(
    private val adapter: BluetoothAdapter?,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
) {
    enum class State { Disconnected, Connecting, Connected, Reconnecting, Error }

    private val _state = MutableStateFlow(State.Disconnected)
    val state: StateFlow<State> = _state.asStateFlow()

    /**
     * 서버에서 수신된 NDJSON 라인 (개행 제거됨).
     * replay = 0 — 늦게 collect 시작한 collector 는 과거 메시지를 못 받음(라이브 스트림).
     * extraBufferCapacity = 64 — emit 측이 잠시 버퍼링 가능, suspend 회피.
     */
    private val _incoming = MutableSharedFlow<String>(
        replay = 0,
        extraBufferCapacity = 64,
    )
    val incoming: SharedFlow<String> = _incoming.asSharedFlow()

    private val scope = CoroutineScope(SupervisorJob() + ioDispatcher)
    private val sendMutex = Mutex()

    @Volatile
    private var socket: BluetoothSocket? = null

    @Volatile
    private var output: OutputStream? = null

    @Volatile
    private var readerJob: Job? = null

    @Volatile
    private var reconnectJob: Job? = null

    /** 사용자가 명시적으로 disconnect 했는가. true 면 자동 재연결 중단. */
    @Volatile
    private var isUserDisconnect: Boolean = false

    /** 마지막으로 성공/시도한 디바이스 주소. 재연결 시 사용. */
    @Volatile
    private var lastAddress: String? = null

    /**
     * 지정 디바이스에 연결한다.
     *
     * @throws SecurityException BLUETOOTH_CONNECT 권한 미허용 시 (Android 12+).
     * @throws IllegalStateException Bluetooth Adapter 가 없거나 disabled 인 경우.
     * @throws IOException 소켓 연결 실패 시 (재연결 코루틴이 자동으로 후속 처리).
     */
    @RequiresPermission(Manifest.permission.BLUETOOTH_CONNECT)
    suspend fun connect(deviceAddress: String) {
        isUserDisconnect = false
        lastAddress = deviceAddress
        connectInternal(deviceAddress)
    }

    /**
     * 명시적 연결 종료. 자동 재연결을 중단하고 소켓을 닫는다.
     */
    suspend fun disconnect() {
        isUserDisconnect = true
        reconnectJob?.cancel()
        reconnectJob = null
        closeSocket()
        _state.value = State.Disconnected
    }

    /**
     * NDJSON 한 줄을 송신한다. 자동으로 trailing `\n` 추가.
     * 동시 호출은 mutex 로 직렬화 — write 도중 다른 send 가 끼어들지 못한다.
     *
     * @return 송신 성공 시 [Result.success]. 미연결이거나 IO 실패 시 [Result.failure].
     */
    suspend fun send(line: String): Result<Unit> = runCatching {
        require(!line.contains('\n')) { "send() line must not contain raw newline" }
        sendMutex.withLock {
            val out = output ?: throw IOException("Socket not connected")
            withContext(ioDispatcher) {
                out.write((line + "\n").toByteArray(Charsets.UTF_8))
                out.flush()
            }
        }
    }.onFailure { Timber.w(it, "send failed: $line") }

    // -------------------------------------------------------------------------------------
    // Internal: connect + reader loop + auto-reconnect
    // -------------------------------------------------------------------------------------

    /** SPP UUID — Bluetooth Classic Serial Port Profile (불변). */
    private val sppUuid: UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")

    @SuppressLint("MissingPermission") // 호출 측 connect()/reconnect()에서 보장
    private suspend fun connectInternal(address: String) {
        val a = adapter ?: throw IllegalStateException("BluetoothAdapter not available")
        if (!a.isEnabled) throw IllegalStateException("Bluetooth disabled")

        _state.value = State.Connecting
        // 기존 연결이 있으면 먼저 정리
        closeSocket()

        try {
            val device = a.getRemoteDevice(address)
            // discovery 가 진행 중이면 connect 가 매우 느려짐 — 반드시 cancel
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                if (a.isDiscovering) a.cancelDiscovery()
            } else {
                @Suppress("DEPRECATION")
                if (a.isDiscovering) a.cancelDiscovery()
            }

            val s = withContext(ioDispatcher) {
                device.createRfcommSocketToServiceRecord(sppUuid).also { it.connect() }
            }
            socket = s
            output = s.outputStream
            _state.value = State.Connected
            Timber.i("Connected to %s", address)

            // 수신 루프 시작
            readerJob = scope.launch { readerLoop(s) }
        } catch (se: SecurityException) {
            // 권한 미허용 — 호출 측에서 권한 요청 후 재시도해야 함. 자동 재연결 의미 없음.
            Timber.w(se, "BLUETOOTH_CONNECT permission missing")
            _state.value = State.Error
            throw se
        } catch (t: Throwable) {
            Timber.w(t, "connect failed: %s", address)
            _state.value = State.Error
            // 사용자 의도가 disconnect 가 아니라면 재연결 시도
            if (!isUserDisconnect) {
                startReconnectLoop()
            }
            throw t
        }
    }

    private suspend fun readerLoop(s: BluetoothSocket) {
        val reader = BufferedReader(InputStreamReader(s.inputStream, Charsets.UTF_8))
        try {
            while (scope.isActive) {
                val line = withContext(ioDispatcher) {
                    runCatching { reader.readLine() }.getOrNull()
                }
                if (line == null) {
                    // null = 스트림 EOF = 끊김
                    Timber.i("Reader EOF — connection closed by peer")
                    break
                }
                if (line.isNotEmpty()) {
                    _incoming.emit(line)
                }
            }
        } catch (ce: CancellationException) {
            throw ce
        } catch (t: Throwable) {
            Timber.w(t, "Reader loop error")
        } finally {
            // EOF 또는 IO 에러 — 자동 재연결 트리거 (사용자 의도가 아닐 때만)
            closeSocket()
            if (!isUserDisconnect) {
                _state.value = State.Reconnecting
                startReconnectLoop()
            }
        }
    }

    /** Exponential backoff 자동 재연결: 1, 2, 4, 8, 16, 32, 60, 60, ... 초 */
    @SuppressLint("MissingPermission")
    private fun startReconnectLoop() {
        reconnectJob?.cancel()
        reconnectJob = scope.launch {
            val delays = longArrayOf(1_000, 2_000, 4_000, 8_000, 16_000, 32_000, 60_000)
            var attempt = 0
            while (isActive && !isUserDisconnect) {
                val waitMs = delays.getOrElse(attempt) { 60_000L }
                Timber.i("Reconnect attempt %d after %dms", attempt + 1, waitMs)
                delay(waitMs)
                if (isUserDisconnect) break
                val addr = lastAddress
                if (addr == null) {
                    Timber.w("No last address — abort reconnect")
                    break
                }
                _state.value = State.Reconnecting
                try {
                    connectInternal(addr)
                    // 성공 — 루프 종료
                    return@launch
                } catch (t: Throwable) {
                    Timber.w(t, "Reconnect attempt %d failed", attempt + 1)
                    attempt++
                }
            }
        }
    }

    private fun closeSocket() {
        readerJob?.cancel()
        readerJob = null
        runCatching { output?.close() }
        runCatching { socket?.close() }
        output = null
        socket = null
    }

    /** 테스트/Cleanup 용. 모든 코루틴 정리. */
    fun shutdown() {
        runBlocking { disconnect() }
        scope.coroutineContext[Job]?.cancel()
    }
}
