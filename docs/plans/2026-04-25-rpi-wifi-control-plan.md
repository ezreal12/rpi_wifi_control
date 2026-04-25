# RPI WiFi Control over Bluetooth — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (or subagent-driven-development) to implement this plan task-by-task.

**Goal:** 안드로이드 앱(Galaxy S25 Ultra)에서 라즈베리파이 4/5의 WiFi를 Classic Bluetooth(SPP/RFCOMM)로 제어하는 풀스택 시스템 구현.

**Architecture:** 양측은 NDJSON 메시지(Request/Response/Event)를 RFCOMM 소켓으로 교환. RPI 측은 Python + BlueZ + NetworkManager(`nmcli`), 안드로이드 측은 Kotlin + Jetpack Compose + `BluetoothSocket`. 서비스는 systemd로 root 실행.

**Tech Stack:** Python 3.11 / asyncio / dbus-python / pygobject / BlueZ 5.x / NetworkManager / Kotlin 2.x / Jetpack Compose / Material 3 / Hilt / kotlinx.serialization / Coroutines.

**Reference:** 전체 명세는 [`2026-04-25-rpi-wifi-control-design.md`](./2026-04-25-rpi-wifi-control-design.md) 참조 (절대 변경 금지).

---

## 병렬 작업 그룹 (6개 서브 에이전트)

각 그룹은 독립적이며 동시 dispatch 가능. 같은 파일을 만지는 그룹은 없음.

| Agent | 책임 | 파일 (절대경로) | 의존성 |
|---|---|---|---|
| **A — Install** | 설치 스크립트 + systemd | `install.sh`, `systemd/rpi-wifi-control.service` | 없음 |
| **B — RPI Protocol** | NDJSON 모델 + 설정 + 로깅 + pyproject | `rpi_service/src/rpi_wifi_control/{protocol.py, config.py, logging_config.py, __init__.py}`, `rpi_service/pyproject.toml`, `rpi_service/tests/test_protocol.py` | 없음 |
| **C — RPI Wifi/System/Network** | nmcli 래퍼 + 시스템 + NM 모니터 | `rpi_service/src/rpi_wifi_control/{wifi_controller.py, system_controller.py, network_monitor.py}`, 단위 테스트 | 없음 (인터페이스 명세는 design.md §6) |
| **D — RPI Bluetooth/Dispatcher/Main** | SPP 서버 + 명령 디스패처 + 이벤트 + 메인 | `rpi_service/src/rpi_wifi_control/{spp_server.py, command_dispatcher.py, event_broadcaster.py, main.py, __main__.py}` | B/C 인터페이스 명세에 따라 import (실제 구현은 병렬, 인터페이스만 합의) |
| **E — Android Infrastructure** | 빌드 + Manifest + Theme + Data layer + DI | `android_app/{settings.gradle.kts, build.gradle.kts, gradle.properties, gradle/, app/build.gradle.kts, app/src/main/AndroidManifest.xml, app/src/main/java/.../{App.kt, MainActivity.kt, di/AppModule.kt, data/**, ui/theme/**}, app/src/main/res/values{,-ko}/strings.xml}` | 없음 |
| **F — Android UI** | 4 화면 + ViewModel + Navigation | `android_app/app/src/main/java/.../ui/{deviceselect, dashboard, wifi, settings, navigation}/**` | E의 Repository 인터페이스(`WifiControlRepository`) — design.md §7.3 명세 따라 호출만 |

---

## 모듈별 핵심 검증 (각 에이전트가 자체 수행)

### A — Install
- `bash -n install.sh` (문법 체크)
- `bash install.sh --help` 출력 확인
- 실제 RPI 환경(현재 working directory)에서 dry-run은 제한적이지만 minimum: `bash -n` 통과 + `--uninstall` 분기 작성

### B — RPI Protocol
- `python3 -m py_compile` 모든 .py
- `python3 -m pytest rpi_service/tests/test_protocol.py -v` 모든 케이스 PASS
- 핵심 케이스: encode/decode 왕복, 잘못된 JSON → ProtocolDecodeError, type 누락 → ProtocolDecodeError

### C — RPI Wifi/System/Network
- `python3 -m py_compile` 모든 .py
- `pytest`로 mock subprocess 기반 단위 테스트 (실제 nmcli 호출 없이 stdout 파싱 검증)
- 핵심: `nmcli -t -f SSID,SIGNAL,SECURITY,IN-USE dev wifi list` 출력 파싱 정확

### D — RPI Bluetooth/Dispatcher/Main
- `python3 -m py_compile` 모든 .py
- `python3 -m rpi_wifi_control --help` 동작 확인 (실제 BT 연결은 systemd 환경 필요)
- main.py가 graceful shutdown(SIGINT/SIGTERM) 처리

### E — Android Infrastructure
- `cd android_app && ls` 구조 확인
- gradle wrapper 정상 (gradlew 실행 가능 권한)
- AndroidManifest XML 유효성
- (Gradle 빌드는 환경 제약상 검증 어려움 — syntax 검증만)

### F — Android UI
- 4개 화면 모두 `@Composable` 어노테이션
- ViewModel이 `@HiltViewModel` + Repository 의존성 주입
- NavGraph가 4개 route 모두 등록
- (Gradle 빌드는 환경 제약상 검증 어려움)

---

## 통합 검증 (모든 에이전트 완료 후 메인 에이전트가 수행)

1. RPI 측 전체 syntax: `find rpi_service -name "*.py" -exec python3 -m py_compile {} \;`
2. install.sh syntax: `bash -n install.sh`
3. 인터페이스 정합성:
   - RPI `protocol.py` 의 명령 카탈로그 ⊂ design.md §4.3
   - Android `Messages.kt` 의 명령 카탈로그 = design.md §4.3
   - 양측 에러 코드 카탈로그 = design.md §4.5
4. 디렉토리 구조: design.md §5와 100% 일치
5. README.md 작성 (빠른 시작 가이드)

---

## 작업 시작 시점

위 6개 에이전트를 **단일 메시지에서 동시 dispatch**한다. 각 에이전트는:

1. `using-superpowers` 스킬 확인 (필수)
2. design.md 정독
3. 자기 영역의 인터페이스 명세 따라 구현
4. 단위 테스트(가능한 경우) 작성 + 실행
5. syntax 검증 통과
6. 결과 보고 (생성/수정 파일 목록 + 검증 결과)

---

## 명령별 nmcli 매핑 (C 에이전트 참고)

| 우리 명령 | nmcli 호출 (예) | 비고 |
|---|---|---|
| `STATUS` | `nmcli -t -f NAME,DEVICE,TYPE c show --active` + `nmcli -t -f IP4.ADDRESS,IP4.GATEWAY device show wlan0` | 두 명령 결과 결합 |
| `SCAN` | `nmcli -t dev wifi rescan` 후 `nmcli -t -f SSID,SIGNAL,SECURITY,IN-USE dev wifi list` | rescan은 실패 무시 |
| `CONNECT_NEW` | `nmcli d wifi connect "<SSID>" password "<PSK>" [hidden yes]` | exit code 4 → AUTH_FAILED, 6 → TIMEOUT |
| `LIST_PROFILES` | `nmcli -t -f NAME,UUID,TYPE,AUTOCONNECT,TIMESTAMP c show` (TYPE=802-11-wireless 필터) | active 여부는 별도 조회 |
| `SWITCH_PROFILE` | `nmcli c up "<NAME>"` | |
| `FORGET_PROFILE` | `nmcli c delete "<NAME>"` | |
| `DISCONNECT` | `nmcli d disconnect wlan0` | |
| `RADIO` | `nmcli radio wifi on/off` | |

> nmcli `-t` 옵션은 `:` 구분자 출력. `:` 자체가 SSID에 있을 수 있어 `-e no` 추가 시 escape 비활성화 주의 필요. 권장: `--escape no` 절대 안 쓰고 그대로 파싱.

---

## D-Bus 패턴 (C, D 에이전트 참고)

### NetworkMonitor (NM 시그널 구독)
```python
import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

DBusGMainLoop(set_as_default=True)
bus = dbus.SystemBus()

# 1. NetworkManager StateChanged 시그널 구독
bus.add_signal_receiver(
    handler_function=on_state_changed,
    signal_name="StateChanged",
    dbus_interface="org.freedesktop.NetworkManager.Device",
    bus_name="org.freedesktop.NetworkManager",
    path_keyword="path",
)
```

### SppServer (BlueZ Profile API)
```python
SPP_UUID = "00001101-0000-1000-8000-00805F9B34FB"
PROFILE_PATH = "/org/bluez/serial_port_profile"

class SppProfile(dbus.service.Object):
    @dbus.service.method("org.bluez.Profile1", in_signature="oha{sv}", out_signature="")
    def NewConnection(self, path, fd, properties):
        # fd는 file descriptor — os.fdopen()로 socket 처럼 read/write
        ...
    
    @dbus.service.method("org.bluez.Profile1", in_signature="o", out_signature="")
    def RequestDisconnection(self, path): ...

# Register
profile_manager = dbus.Interface(
    bus.get_object("org.bluez", "/org/bluez"),
    "org.bluez.ProfileManager1",
)
profile_manager.RegisterProfile(PROFILE_PATH, SPP_UUID, {
    "Name": "RPi WiFi Control",
    "Role": "server",
    "Channel": dbus.UInt16(22),  # 또는 auto
    "RequireAuthentication": False,
    "RequireAuthorization": False,
})
```

> `os.fdopen(fd, "rb")` / `"wb"` 로 파일 객체 만들어서 readline/write 사용 권장. asyncio 통합 시 `loop.add_reader` 또는 `asyncio.StreamReader` 변환.

---

## 안드로이드 BluetoothSocket 패턴 (E 참고)

```kotlin
val device: BluetoothDevice = adapter.getRemoteDevice(address)
val socket = device.createRfcommSocketToServiceRecord(
    UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
)
adapter.cancelDiscovery()  // 필수
withContext(Dispatchers.IO) {
    socket.connect()  // blocking
    val input = socket.inputStream.bufferedReader()
    val output = socket.outputStream
    
    // 송신
    output.write(("$json\n").toByteArray())
    output.flush()
    
    // 수신 루프 (별도 코루틴)
    while (isActive) {
        val line = input.readLine() ?: break  // 끊김
        emit(line)
    }
}
```

권한:
- `android.permission.BLUETOOTH_CONNECT` (Android 12+) 런타임
- `android.permission.BLUETOOTH_SCAN` (Android 12+) 런타임
- AndroidManifest의 `<uses-feature android:name="android.hardware.bluetooth_classic" android:required="true" />`

---

## Edge-to-edge 처리 (E 참고)

```kotlin
// MainActivity.onCreate
enableEdgeToEdge()
setContent {
    AppTheme {
        // Scaffold + WindowInsets.systemBars 처리
        Scaffold(
            modifier = Modifier.fillMaxSize(),
        ) { padding -> /* ... */ }
    }
}
```

`build.gradle.kts (app)`:
```kotlin
android {
    compileSdk = 35
    defaultConfig {
        minSdk = 31
        targetSdk = 35
    }
}
```

---

## Material 3 Dynamic Color (E 참고)

```kotlin
@Composable
fun AppTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    dynamicColor: Boolean = true,  // Android 12+ Material You
    content: @Composable () -> Unit,
) {
    val colorScheme = when {
        dynamicColor && Build.VERSION.SDK_INT >= 31 -> {
            val ctx = LocalContext.current
            if (darkTheme) dynamicDarkColorScheme(ctx) else dynamicLightColorScheme(ctx)
        }
        darkTheme -> darkColorScheme()
        else -> lightColorScheme()
    }
    MaterialTheme(colorScheme = colorScheme, typography = Typography, content = content)
}
```

---

## 끝

이 플랜대로 6개 에이전트를 동시에 dispatch한다. 각 에이전트는 design.md를 가이드로 자기 영역만 작업하고, 메인 에이전트가 결과를 통합 검증한다.
