# RPI WiFi Control over Bluetooth — Design Document

**Created:** 2026-04-25
**Status:** Approved (사용자 승인 완료, 모든 결정사항 확정)
**Target:** Galaxy S25 Ultra (Android 15) ↔ Raspberry Pi 4/5 (Raspberry Pi OS Bookworm 64-bit)

---

## 1. 프로젝트 개요

안드로이드 앱과 라즈베리파이를 **Classic Bluetooth (SPP/RFCOMM)** 로 연결하여 라즈베리파이의 **WiFi 연결을 제어**한다. 초기 프로비저닝(헤드리스 RPI 첫 설정)부터 운영 중 WiFi 변경, 등록된 프로필 간 전환까지 모두 지원한다.

라즈베리파이 측에는 **올인원 bash 설치 스크립트**(`install.sh`)를 제공한다. 스크립트는 OS 점검 → 시스템 패키지 설치 → 애플리케이션 배치 → Bluetooth 설정 → systemd 서비스 등록까지 수행하여 부팅 후 자동 실행을 보장한다.

---

## 2. 합의된 핵심 결정사항

| 항목 | 결정 |
|---|---|
| 사용 시나리오 | D — 초기 프로비저닝 + 운영 중 WiFi 변경 + 프로필 관리 |
| 통신 방식 | **Classic Bluetooth SPP/RFCOMM** (BLE 아님) |
| WiFi 제어 도구 | **NetworkManager (`nmcli`)** — Bookworm 표준 |
| 인증 | **A (페어링이 곧 인증)** — 본인 사용 한정 |
| 메시지 프로토콜 | **NDJSON** (Newline-Delimited JSON) over RFCOMM |
| 메시지 패턴 | **Request/Response (id 매칭) + Server Events** |
| 클라이언트 정책 | **단일 클라이언트** (한 번에 1개 안드로이드만) |
| RPI 명령 처리 | **순차(직렬) 큐** |
| 안드로이드 재연결 | **자동 (exponential backoff: 1s, 2s, 4s, 8s, … max 60s)** |
| 안드로이드 UI | **Kotlin + Jetpack Compose + Material 3** |
| Android minSdk | **31 (Android 12)** |
| Android targetSdk | **35 (Android 15, S25 Ultra 기본)** |
| 설치 스크립트 형식 | **단일 bash (`install.sh`)** |
| 설치 OS 범위 | **Raspberry Pi OS Bookworm 64-bit + RPi 4/5만** |
| systemd 서비스 사용자 | **root** (nmcli + bluez DBus 권한) |

---

## 3. 시스템 아키텍처

### 3.1 컴포넌트 다이어그램

```
┌────────────────────────────────────────────────────────────────────┐
│                     Galaxy S25 Ultra (Android 15)                   │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────────────────┐  │
│  │ Compose UI  │→ │  ViewModel   │→ │  WifiControlRepository   │  │
│  │ (4 screens) │← │ (StateFlow)  │← │  (NDJSON enc/dec)        │  │
│  └─────────────┘  └──────────────┘  └──────────┬───────────────┘  │
│                                                 │                   │
│                                          ┌──────▼────────────────┐ │
│                                          │ BluetoothSppClient    │ │
│                                          │ (BluetoothSocket +    │ │
│                                          │  자동 재연결 + 코루틴)│ │
│                                          └──────┬────────────────┘ │
└─────────────────────────────────────────────────┼──────────────────┘
                                                   │ RFCOMM (SPP)
                                                   │ UUID 00001101-...
                                                   │ NDJSON over socket
┌──────────────────────────────────────────────────▼──────────────────┐
│                  Raspberry Pi 4/5 (Bookworm 64-bit)                  │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │            rpi-wifi-control.service (systemd, root)          │  │
│  │  ┌─────────────────┐                                         │  │
│  │  │ SppServer       │  ← BlueZ D-Bus Profile API              │  │
│  │  │ (단일 클라이언트│  ← RFCOMM listener                      │  │
│  │  │  + 메시지 파서) │                                         │  │
│  │  └────────┬────────┘                                         │  │
│  │           │ Command 객체                                     │  │
│  │  ┌────────▼────────┐    ┌──────────────────────┐            │  │
│  │  │ CommandDispatcher│ → │ WifiController        │ subprocess │  │
│  │  │ (순차 큐 + 타임 │   │ (nmcli 래퍼)          │ → nmcli    │  │
│  │  │  아웃 + 에러)   │   └──────────────────────┘            │  │
│  │  │                 │   ┌──────────────────────┐            │  │
│  │  │                 │ → │ SystemController      │ subprocess │  │
│  │  │                 │   │ (info/reboot/...)     │ → 시스템   │  │
│  │  │                 │   └──────────────────────┘            │  │
│  │  └────────┬────────┘                                       │  │
│  │           │ Event                                          │  │
│  │  ┌────────▼────────┐    ┌──────────────────────┐          │  │
│  │  │ EventBroadcaster│ ← │ NetworkMonitor        │ ← D-Bus  │  │
│  │  │ (NDJSON 송신)   │   │ (NM 상태 변화 구독)   │ NetMgr   │  │
│  │  └─────────────────┘   └──────────────────────┘          │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  BlueZ (bluetoothd) ◄──── D-Bus ────► SppServer                    │
│  NetworkManager     ◄──── D-Bus ────► WifiController/NetworkMonitor│
└─────────────────────────────────────────────────────────────────────┘
```

### 3.2 핵심 원칙

1. **단일 클라이언트 + 직렬 처리** — race condition 제거
2. **이벤트 기반 알림** — `NetworkMonitor`가 NM의 D-Bus 시그널을 구독, 폴링 0
3. **Subprocess 격리** — `nmcli` 호출은 외부 프로세스, 실패해도 메인 서비스 살아있음
4. **Compose 단방향 데이터 흐름** — UI → ViewModel → Repository → BluetoothClient (역방향은 StateFlow)

---

## 4. 메시지 프로토콜 명세 (절대 변경 금지 — 양측 코드의 계약)

### 4.1 프레이밍

- 한 줄(`\n`) = 한 JSON 객체 = 한 메시지
- UTF-8 인코딩
- 각 메시지는 trailing `\n` 필수
- 메시지 내부에 raw `\n` 금지 (JSON 인코딩 시 자동 escape)

### 4.2 공통 필드 스키마

```typescript
type Message = Request | Response | Event;

interface Request {
  type: "request";
  id: string;        // 클라이언트 생성 UUID v4
  cmd: string;       // 명령 이름 (예: "STATUS", "SCAN", ...)
  data?: object;     // 명령별 페이로드
}

interface Response {
  type: "response";
  id: string;        // 매칭되는 Request의 id
  ok: boolean;
  data?: object;     // 성공 시 응답 페이로드
  error?: { code: string; message: string }; // 실패 시
}

interface Event {
  type: "event";
  cmd: string;       // 이벤트 이름 (예: "WIFI_DISCONNECTED")
  data?: object;     // 이벤트 페이로드
  // 주의: id 필드 없음 — Request와 매칭되지 않음
}
```

### 4.3 명령 카탈로그 (총 11개)

#### 4.3.1 `STATUS` — 현재 WiFi 연결 정보

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"STATUS"}
// Response (연결 상태)
{"type":"response","id":"<uuid>","ok":true,"data":{
  "connected": true,
  "ssid": "HomeWiFi",
  "signal": 78,           // 0-100
  "ip": "192.168.1.42",
  "gateway": "192.168.1.1",
  "security": "WPA2"
}}
// Response (미연결)
{"type":"response","id":"<uuid>","ok":true,"data":{"connected":false}}
```

#### 4.3.2 `SCAN` — 주변 WiFi 스캔

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"SCAN"}
// Response
{"type":"response","id":"<uuid>","ok":true,"data":{
  "networks":[
    {"ssid":"HomeWiFi","signal":78,"security":"WPA2","known":true},
    {"ssid":"Cafe5G","signal":42,"security":"WPA3","known":false}
  ]
}}
```

`known`은 NetworkManager에 이미 저장된 프로필 여부.

#### 4.3.3 `CONNECT_NEW` — 새 SSID에 연결 (프로필 자동 생성)

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"CONNECT_NEW","data":{
  "ssid":"HomeWiFi",
  "password":"secretpass",
  "hidden":false
}}
// 진행 중 Events
{"type":"event","cmd":"WIFI_CONNECTING","data":{"ssid":"HomeWiFi"}}
// Response (성공)
{"type":"response","id":"<uuid>","ok":true,"data":{
  "ssid":"HomeWiFi","ip":"192.168.1.42","profile_id":"HomeWiFi"
}}
// Response (실패)
{"type":"response","id":"<uuid>","ok":false,
  "error":{"code":"WIFI_AUTH_FAILED","message":"비밀번호가 올바르지 않습니다"}}
```

#### 4.3.4 `LIST_PROFILES` — 저장된 WiFi 프로필 목록

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"LIST_PROFILES"}
// Response
{"type":"response","id":"<uuid>","ok":true,"data":{
  "profiles":[
    {"id":"HomeWiFi","ssid":"HomeWiFi","active":true,"autoconnect":true,
     "last_connected":"2026-04-25T08:30:00Z"},
    {"id":"Office","ssid":"Office","active":false,"autoconnect":true,
     "last_connected":"2026-04-22T14:15:00Z"}
  ]
}}
```

#### 4.3.5 `SWITCH_PROFILE` — 저장된 프로필 활성화

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"SWITCH_PROFILE","data":{"profile_id":"Office"}}
// Events
{"type":"event","cmd":"WIFI_CONNECTING","data":{"ssid":"Office"}}
// Response
{"type":"response","id":"<uuid>","ok":true,"data":{"ssid":"Office","ip":"10.0.0.5"}}
```

#### 4.3.6 `FORGET_PROFILE` — 저장된 프로필 삭제

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"FORGET_PROFILE","data":{"profile_id":"OldWiFi"}}
// Response
{"type":"response","id":"<uuid>","ok":true,"data":{"deleted":"OldWiFi"}}
```

#### 4.3.7 `DISCONNECT` — 현재 WiFi 연결 해제 (프로필 유지)

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"DISCONNECT"}
// Response
{"type":"response","id":"<uuid>","ok":true,"data":{}}
```

#### 4.3.8 `RADIO` — WiFi 라디오 켜기/끄기

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"RADIO","data":{"on":false}}
// Response
{"type":"response","id":"<uuid>","ok":true,"data":{"on":false}}
```

#### 4.3.9 `SYS_INFO` (기능 a) — 시스템 정보

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"SYS_INFO"}
// Response
{"type":"response","id":"<uuid>","ok":true,"data":{
  "hostname":"raspberrypi",
  "model":"Raspberry Pi 5 Model B Rev 1.0",
  "os":"Raspberry Pi OS 12 (bookworm)",
  "kernel":"6.6.20+rpt-rpi-2712",
  "cpu_temp_c":42.3,
  "uptime_seconds":86400,
  "mac_wlan0":"DC:A6:32:XX:XX:XX",
  "mac_eth0":"DC:A6:32:YY:YY:YY",
  "service_version":"0.1.0"
}}
```

#### 4.3.10 `REBOOT` / `SHUTDOWN` (기능 f) — 시스템 재부팅/종료

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"REBOOT","data":{"confirm":true}}
{"type":"request","id":"<uuid>","cmd":"SHUTDOWN","data":{"confirm":true}}
// Response (즉시 응답 후 5초 뒤 실행)
{"type":"response","id":"<uuid>","ok":true,"data":{"will_execute_in_seconds":5}}
```

`confirm:true` 누락 시 `error.code = "CONFIRMATION_REQUIRED"`. 실행 직전 `BYE` 이벤트 송신.

#### 4.3.11 `NET_STATUS` (기능 g) — 이더넷 + Bluetooth 상태

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"NET_STATUS"}
// Response
{"type":"response","id":"<uuid>","ok":true,"data":{
  "ethernet":{"connected":true,"interface":"eth0","ip":"192.168.0.10",
              "speed_mbps":1000,"duplex":"full"},
  "bluetooth":{"powered":true,"discoverable":true,"connected_device":"Galaxy S25 Ultra",
               "address":"DC:A6:32:ZZ:ZZ:ZZ","alias":"RPi-WiFi-Control"},
  "wifi":{"radio":"on","interface":"wlan0"}
}}
```

#### 4.3.12 `PING` (heartbeat — 카탈로그 12번째지만 위에서 11개로 셈)

```jsonc
// Request
{"type":"request","id":"<uuid>","cmd":"PING"}
// Response (즉시)
{"type":"response","id":"<uuid>","ok":true,"data":{"pong":true,"server_time":"2026-04-25T17:00:00Z"}}
```

> 사용자가 정의한 11개 명령 외에 `PING`은 heartbeat 용도로 양측 모두 구현. 사용자 노출 명령은 11개.

### 4.4 서버 이벤트 카탈로그 (자발적 송신)

| Event | 트리거 | data |
|---|---|---|
| `WIFI_CONNECTING` | 연결 시도 시작 | `{ssid}` |
| `WIFI_CONNECTED` | 연결 완료 | `{ssid, ip}` |
| `WIFI_DISCONNECTED` | 연결 해제 | `{ssid?, reason}` |
| `WIFI_RECONNECTED` | 재연결 성공 | `{ssid}` |
| `SIGNAL_CHANGED` | 신호 강도 5%↑ 변화 (최소 30초 간격) | `{signal}` |
| `BYE` | 서비스가 곧 종료됨 (REBOOT/SHUTDOWN 직전) | `{reason}` |

### 4.5 에러 코드 카탈로그

| Code | 의미 | HTTP 등가 |
|---|---|---|
| `INVALID_REQUEST` | JSON/스키마 불량 | 400 |
| `UNKNOWN_COMMAND` | 정의되지 않은 cmd | 400 |
| `MISSING_FIELD` | 필수 필드 누락 (`error.message`에 어느 필드인지) | 400 |
| `CONFIRMATION_REQUIRED` | 위험 명령에 `confirm:true` 누락 | 400 |
| `WIFI_AUTH_FAILED` | 비밀번호 불일치 | — |
| `WIFI_TIMEOUT` | 연결 시도 타임아웃 | — |
| `PROFILE_NOT_FOUND` | 존재하지 않는 profile_id | 404 |
| `BUSY` | 다른 명령이 진행 중 (이론상 직렬 큐라 발생 안 함) | 409 |
| `PERMISSION_DENIED` | 시스템 권한 부족 | 403 |
| `INTERNAL_ERROR` | nmcli/시스템 호출 실패 | 500 |

### 4.6 타임아웃 정책

| 명령 | 타임아웃 |
|---|---|
| `PING`, `STATUS`, `LIST_PROFILES`, `NET_STATUS`, `SYS_INFO`, `RADIO`, `DISCONNECT`, `FORGET_PROFILE` | 5초 |
| `SCAN` | 15초 |
| `CONNECT_NEW`, `SWITCH_PROFILE` | 30초 |
| `REBOOT`, `SHUTDOWN` | 즉시 응답 (5초 뒤 실제 실행) |
| **Heartbeat 간격** | 안드로이드가 10초마다 `PING` 전송 |
| **응답 대기 타임아웃** | 위 표 + 5초 grace |

---

## 5. 디렉토리 구조

```
/home/siusiu/rpi_wifi_control/
├── CLAUDE.md                                # 기존
├── README.md                                # 신규 (전체 사용 안내)
├── docs/
│   └── plans/
│       ├── 2026-04-25-rpi-wifi-control-design.md   # 본 문서
│       └── 2026-04-25-rpi-wifi-control-plan.md     # 구현 플랜
├── install.sh                               # 단일 bash 설치 스크립트
├── systemd/
│   └── rpi-wifi-control.service             # systemd unit 파일
├── rpi_service/                             # RPI 측 Python 서비스
│   ├── pyproject.toml
│   ├── README.md
│   ├── src/
│   │   └── rpi_wifi_control/
│   │       ├── __init__.py
│   │       ├── __main__.py                  # python -m rpi_wifi_control
│   │       ├── main.py                      # 진입점, 컴포넌트 조립
│   │       ├── config.py                    # 설정 로드
│   │       ├── logging_config.py            # 로깅 설정
│   │       ├── protocol.py                  # NDJSON 메시지 모델, 직렬화
│   │       ├── spp_server.py                # BlueZ D-Bus Profile + RFCOMM
│   │       ├── command_dispatcher.py        # 직렬 큐 + 타임아웃 + 에러
│   │       ├── wifi_controller.py           # nmcli 래퍼
│   │       ├── system_controller.py         # 시스템 정보, reboot/shutdown
│   │       ├── network_monitor.py           # NM D-Bus 시그널 구독
│   │       └── event_broadcaster.py         # 이벤트 송신
│   └── tests/
│       ├── __init__.py
│       ├── test_protocol.py
│       ├── test_wifi_controller.py
│       └── test_system_controller.py
└── android_app/
    ├── settings.gradle.kts
    ├── build.gradle.kts
    ├── gradle.properties
    ├── gradle/
    │   └── wrapper/
    │       ├── gradle-wrapper.properties
    │       └── gradle-wrapper.jar
    ├── gradlew
    ├── gradlew.bat
    └── app/
        ├── build.gradle.kts
        ├── proguard-rules.pro
        └── src/main/
            ├── AndroidManifest.xml
            ├── java/com/example/rpiwifictrl/
            │   ├── App.kt
            │   ├── MainActivity.kt
            │   ├── di/
            │   │   └── AppModule.kt
            │   ├── data/
            │   │   ├── BluetoothSppClient.kt
            │   │   ├── WifiControlRepository.kt
            │   │   └── model/
            │   │       └── Messages.kt
            │   └── ui/
            │       ├── theme/
            │       │   ├── Color.kt
            │       │   ├── Theme.kt
            │       │   └── Type.kt
            │       ├── navigation/
            │       │   └── NavGraph.kt
            │       ├── deviceselect/
            │       │   ├── DeviceSelectScreen.kt
            │       │   └── DeviceSelectViewModel.kt
            │       ├── dashboard/
            │       │   ├── DashboardScreen.kt
            │       │   └── DashboardViewModel.kt
            │       ├── wifi/
            │       │   ├── WifiManagementScreen.kt
            │       │   └── WifiManagementViewModel.kt
            │       └── settings/
            │           ├── SettingsScreen.kt
            │           └── SettingsViewModel.kt
            └── res/
                ├── values/
                │   ├── strings.xml
                │   └── themes.xml
                ├── values-ko/
                │   └── strings.xml
                ├── drawable/
                │   └── ic_launcher_foreground.xml
                └── mipmap-anydpi-v26/
                    └── ic_launcher.xml
```

---

## 6. RPI 측 모듈 인터페이스 명세

### 6.1 `protocol.py` — 메시지 모델 + NDJSON 인/디코더

```python
from dataclasses import dataclass
from typing import Any, Optional

@dataclass(frozen=True)
class Request:
    id: str
    cmd: str
    data: dict[str, Any]

@dataclass(frozen=True)
class Response:
    id: str
    ok: bool
    data: dict[str, Any] | None = None
    error: dict[str, str] | None = None

@dataclass(frozen=True)
class Event:
    cmd: str
    data: dict[str, Any]

@dataclass(frozen=True)
class ProtocolError:
    code: str
    message: str

# Public API
def encode(message: Request | Response | Event) -> bytes:
    """NDJSON 한 줄(끝에 \n) 바이트로 직렬화."""

def decode(line: bytes) -> Request | Response | Event:
    """NDJSON 한 줄을 파싱. 실패 시 ProtocolDecodeError."""

class ProtocolDecodeError(Exception):
    """JSON 파싱 실패 또는 스키마 불일치."""
```

### 6.2 `wifi_controller.py` — nmcli 래퍼

```python
class WifiController:
    def __init__(self, iface: str = "wlan0"): ...
    
    async def get_status(self) -> dict:
        """현재 연결된 WiFi 정보. {connected, ssid?, signal?, ip?, gateway?, security?}"""
    
    async def scan(self) -> list[dict]:
        """주변 네트워크 스캔. [{ssid, signal, security, known}, ...]"""
    
    async def connect_new(self, ssid: str, password: str, hidden: bool = False) -> dict:
        """새 SSID로 연결. 성공 시 {ssid, ip, profile_id}, 실패 시 raise WifiError."""
    
    async def list_profiles(self) -> list[dict]:
        """저장된 프로필. [{id, ssid, active, autoconnect, last_connected?}, ...]"""
    
    async def switch_profile(self, profile_id: str) -> dict:
        """프로필 활성화. 성공 시 {ssid, ip}."""
    
    async def forget_profile(self, profile_id: str) -> None: ...
    async def disconnect(self) -> None: ...
    async def set_radio(self, on: bool) -> bool: ...

class WifiError(Exception):
    def __init__(self, code: str, message: str): ...
```

### 6.3 `system_controller.py`

```python
class SystemController:
    async def get_sys_info(self) -> dict:
        """{hostname, model, os, kernel, cpu_temp_c, uptime_seconds,
            mac_wlan0?, mac_eth0?, service_version}"""
    
    async def get_net_status(self) -> dict:
        """{ethernet:{...}, bluetooth:{...}, wifi:{...}}"""
    
    async def reboot(self, delay_seconds: int = 5) -> None:
        """비동기 예약. 즉시 반환, delay 후 system reboot."""
    
    async def shutdown(self, delay_seconds: int = 5) -> None: ...
```

### 6.4 `network_monitor.py`

```python
from typing import Callable, Awaitable

class NetworkMonitor:
    def __init__(self, on_event: Callable[[str, dict], Awaitable[None]]): ...
    
    async def start(self) -> None:
        """NetworkManager의 D-Bus PropertiesChanged 시그널 구독.
        WiFi 상태 변화 감지 시 on_event(event_name, data) 호출.
        event_name ∈ {WIFI_CONNECTED, WIFI_DISCONNECTED, WIFI_RECONNECTED, SIGNAL_CHANGED}."""
    
    async def stop(self) -> None: ...
```

### 6.5 `spp_server.py`

```python
from typing import Callable, Awaitable

class SppServer:
    """BlueZ D-Bus Profile API로 SPP 등록 + RFCOMM 소켓 listener.
    단일 클라이언트만 허용 (두 번째 연결은 즉시 reject)."""
    
    SPP_UUID = "00001101-0000-1000-8000-00805F9B34FB"
    
    def __init__(self,
                 on_message: Callable[[bytes], Awaitable[None]],
                 on_connect: Callable[[], Awaitable[None]],
                 on_disconnect: Callable[[], Awaitable[None]],
                 alias: str = "RPi-WiFi-Control"): ...
    
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    async def send(self, line: bytes) -> None:
        """현재 연결된 클라이언트에 한 줄 송신. 미연결 시 silently drop."""
    
    @property
    def is_connected(self) -> bool: ...
```

### 6.6 `command_dispatcher.py`

```python
from typing import Callable, Awaitable

class CommandDispatcher:
    """순차(직렬) 명령 큐. 한 번에 하나의 명령만 처리.
    명령 → handler 매핑. 타임아웃은 명령별 설정.
    응답은 send_response 콜백으로 반환."""
    
    def __init__(self,
                 wifi: WifiController,
                 system: SystemController,
                 send: Callable[[bytes], Awaitable[None]]): ...
    
    async def handle(self, request: Request) -> None:
        """Request 수신 → 직렬 큐에 enqueue → 처리 → Response 송신.
        에러 발생 시 자동으로 Response(ok=false) 송신."""
    
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
```

명령별 타임아웃은 `protocol.py`의 `COMMAND_TIMEOUTS: dict[str, float]`로 관리.

### 6.7 `event_broadcaster.py`

```python
class EventBroadcaster:
    def __init__(self, send: Callable[[bytes], Awaitable[None]]): ...
    
    async def emit(self, event_name: str, data: dict) -> None:
        """Event(cmd=event_name, data=data) → encode → send."""
```

### 6.8 `main.py` — 컴포넌트 조립 & 메인 루프

```python
async def amain():
    config = load_config()
    setup_logging(config)
    
    wifi = WifiController()
    system = SystemController()
    
    spp_server: SppServer = ...  # send 콜백 미리 정의
    broadcaster = EventBroadcaster(send=spp_server.send)
    monitor = NetworkMonitor(on_event=broadcaster.emit)
    dispatcher = CommandDispatcher(wifi, system, send=spp_server.send)
    
    spp_server = SppServer(
        on_message=lambda line: dispatcher.handle(decode(line)),
        on_connect=lambda: ...,
        on_disconnect=lambda: ...,
        alias=config.bt_alias,
    )
    
    await asyncio.gather(spp_server.start(), monitor.start(), dispatcher.start())
    # 종료 시 graceful shutdown

def main():
    asyncio.run(amain())

if __name__ == "__main__":
    main()
```

---

## 7. Android 측 모듈 인터페이스 명세

### 7.1 `data/model/Messages.kt`

```kotlin
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.SerialName

@Serializable
sealed class Message {
    abstract val type: String
}

@Serializable
@SerialName("request")
data class Request(
    override val type: String = "request",
    val id: String,
    val cmd: String,
    val data: JsonElement? = null,
) : Message()

@Serializable
@SerialName("response")
data class Response(
    override val type: String = "response",
    val id: String,
    val ok: Boolean,
    val data: JsonElement? = null,
    val error: ErrorPayload? = null,
) : Message()

@Serializable
@SerialName("event")
data class Event(
    override val type: String = "event",
    val cmd: String,
    val data: JsonElement? = null,
) : Message()

@Serializable
data class ErrorPayload(val code: String, val message: String)

// 명령별 데이터 페이로드 모델 (예시)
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
data class WifiNetwork(val ssid: String, val signal: Int, val security: String, val known: Boolean)

@Serializable
data class WifiProfile(
    val id: String,
    val ssid: String,
    val active: Boolean,
    val autoconnect: Boolean,
    @SerialName("last_connected") val lastConnected: String? = null,
)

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

// ... NetStatus, EthernetStatus, BluetoothStatus, WifiRadioStatus 추가
```

### 7.2 `data/BluetoothSppClient.kt`

```kotlin
class BluetoothSppClient(
    private val adapter: BluetoothAdapter,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
) {
    enum class State { Disconnected, Connecting, Connected, Reconnecting, Error }
    
    val state: StateFlow<State>
    val incoming: SharedFlow<String>  // NDJSON 라인 (하나씩)
    
    suspend fun connect(deviceAddress: String) {
        // BluetoothSocket 생성, SPP UUID, 자동 재연결 (exponential backoff)
    }
    
    suspend fun disconnect()
    
    suspend fun send(line: String): Result<Unit>  // 한 줄 + '\n'
    
    // 내부:
    // - Socket I/O는 ioDispatcher에서
    // - 끊김 감지 시 자동 재연결 (1s, 2s, 4s, 8s, 16s, 32s, 60s, 60s, ...)
    // - 사용자가 disconnect() 호출하면 재연결 중단
}
```

### 7.3 `data/WifiControlRepository.kt`

```kotlin
class WifiControlRepository(
    private val client: BluetoothSppClient,
    private val json: Json,
) {
    val connectionState: StateFlow<BluetoothSppClient.State> = client.state
    val events: SharedFlow<Event>  // 서버에서 푸시한 이벤트
    
    suspend fun connect(deviceAddress: String)
    suspend fun disconnect()
    
    // 명령 호출 (Request 송신 + id 매칭 응답 대기)
    suspend fun status(): Result<WifiStatus>
    suspend fun scan(): Result<List<WifiNetwork>>
    suspend fun connectNew(ssid: String, password: String, hidden: Boolean = false): Result<Unit>
    suspend fun listProfiles(): Result<List<WifiProfile>>
    suspend fun switchProfile(profileId: String): Result<Unit>
    suspend fun forgetProfile(profileId: String): Result<Unit>
    suspend fun disconnectWifi(): Result<Unit>
    suspend fun setRadio(on: Boolean): Result<Boolean>
    suspend fun sysInfo(): Result<SystemInfo>
    suspend fun netStatus(): Result<NetStatus>
    suspend fun reboot(): Result<Unit>
    suspend fun shutdown(): Result<Unit>
    
    // 내부:
    // - 각 호출마다 UUID 생성, in-flight map에 등록
    // - 서버 응답 도착 시 id 매칭하여 resume
    // - 타임아웃 시 cancel + 에러
    // - heartbeat: 10초마다 ping 자동 전송
}
```

### 7.4 ViewModel 명세

각 화면당 1개 ViewModel. 모두 `WifiControlRepository`를 Hilt로 주입받는다.

```kotlin
@HiltViewModel
class DashboardViewModel @Inject constructor(
    private val repo: WifiControlRepository,
) : ViewModel() {
    val uiState: StateFlow<DashboardUiState>
    fun refresh()
    fun reboot()
    fun shutdown()
}

data class DashboardUiState(
    val status: WifiStatus? = null,
    val sysInfo: SystemInfo? = null,
    val netStatus: NetStatus? = null,
    val isLoading: Boolean = false,
    val error: String? = null,
)
```

다른 ViewModel도 같은 패턴.

---

## 8. 안드로이드 화면 흐름 (4 screens)

### 8.1 DeviceSelectScreen
- 페어링된 RPi 디바이스 목록 (Bluetooth name에 "RPi-WiFi-Control" 포함된 것 우선 표시)
- "시스템 페어링 화면 열기" 버튼 → `Intent(ACTION_BLUETOOTH_SETTINGS)`
- 디바이스 선택 → `Repository.connect(deviceAddress)` → 연결 성공 시 Dashboard로 navigate
- 로딩/에러 상태 표시

### 8.2 DashboardScreen (메인)
- 상단 카드: 현재 연결된 WiFi (SSID, signal bar, IP)
- 중간 카드: 시스템 정보 (모델, hostname, CPU 온도, uptime)
- 카드: 이더넷/블루투스 상태 (NET_STATUS)
- 액션 버튼 row: [WiFi 관리] [재부팅] [종료]
- 재부팅/종료는 다이얼로그 컨펌 후 호출
- pull-to-refresh
- 연결 끊김 시 토스트 + 자동 재연결 인디케이터

### 8.3 WifiManagementScreen
- TabRow: [저장된 프로필] [주변 네트워크]
- 저장된 프로필 탭: 프로필 카드 리스트 (active 표시, [전환] [삭제] 버튼)
- 주변 네트워크 탭: 스캔 결과 리스트, [연결] 클릭 시 비밀번호 다이얼로그
- 새 네트워크 추가 버튼 (숨겨진 SSID 직접 입력)
- 진행 중 이벤트(`WIFI_CONNECTING` 등) 토스트/인라인 표시

### 8.4 SettingsScreen
- RPi 디바이스 별칭 (로컬 저장)
- 자동 재연결 on/off
- 다크/라이트 모드 토글 (시스템/라이트/다크)
- 언어 (시스템/한국어/English)
- 앱 버전 / 라이브러리 라이선스

### 8.5 Navigation
```kotlin
sealed class Screen(val route: String) {
    object DeviceSelect : Screen("device_select")
    object Dashboard : Screen("dashboard")
    object WifiManagement : Screen("wifi_management")
    object Settings : Screen("settings")
}
```

`NavGraph`는 `App.kt`의 `MainActivity`에서 `NavHost`로 구성.

---

## 9. 설치 스크립트 (`install.sh`) 동작

### 9.1 실행 형태
```bash
sudo bash install.sh                 # 기본 설치
sudo bash install.sh --uninstall     # 완전 제거
sudo bash install.sh --reinstall     # 기존 정리 후 재설치
sudo bash install.sh --no-enable     # systemd enable 생략
sudo bash install.sh --bt-name "MyName"  # Bluetooth alias 커스터마이즈
```

### 9.2 7단계 (이미 합의)

1. 사전 점검 (RPi 모델, OS, 64-bit, 인터넷)
2. 시스템 패키지 설치 (`bluez bluez-tools python3 python3-pip python3-dbus python3-gi network-manager rfkill`)
3. 애플리케이션 배치 (`/opt/rpi-wifi-control/`)
4. Bluetooth 설정 (`/etc/bluetooth/main.conf`, alias, discoverable)
5. systemd 서비스 등록 (`/etc/systemd/system/rpi-wifi-control.service`)
6. 사후 검증 (서비스 active, BT MAC 출력)
7. 안내 출력 (안드로이드 앱 페어링 방법)

### 9.3 systemd 서비스 정의

```ini
[Unit]
Description=RPi WiFi Control over Bluetooth
After=bluetooth.service NetworkManager.service
Requires=bluetooth.service NetworkManager.service

[Service]
Type=simple
ExecStart=/usr/bin/python3 -m rpi_wifi_control
WorkingDirectory=/opt/rpi-wifi-control
Restart=on-failure
RestartSec=5
User=root
StandardOutput=journal
StandardError=journal
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

---

## 10. 데이터 흐름 (시나리오 별)

### 10.1 새 WiFi 연결 (CONNECT_NEW)

```
User → DashboardScreen → "WiFi 관리" 탭 → 주변 네트워크 → SSID 선택
  → 비밀번호 입력 다이얼로그 → 확인
  → WifiManagementViewModel.connectNew(ssid, password)
  → WifiControlRepository.connectNew()
    → BluetoothSppClient.send(NDJSON Request, id=uuid)
      ↓ RFCOMM
RPi: SppServer.on_message → CommandDispatcher.handle()
  → WifiController.connect_new(ssid, password)
    → subprocess: nmcli d wifi connect SSID password PASS
    → NetworkManager 진행 중 시그널 → NetworkMonitor → EventBroadcaster.emit("WIFI_CONNECTING")
      ↓ RFCOMM
Android: BluetoothSppClient.incoming → Repository.events → ViewModel state → UI 토스트
    → nmcli 성공 → CommandDispatcher가 Response(ok=true) 송신
      ↓ RFCOMM
Android: Repository에서 id 매칭 → suspend 함수 resume → ViewModel uiState 갱신
```

### 10.2 자동 재연결

```
RFCOMM 끊김 감지 (read 0 bytes / IOException)
  → BluetoothSppClient.state = Reconnecting
  → 1초 대기 → connect 시도
  → 실패 → 2초 대기 → 시도
  → 성공 → state = Connected
  → ViewModel은 state를 관찰하므로 자동으로 UI 갱신
```

---

## 11. 에러 처리 정책

### 11.1 RPI 측

- 모든 `WifiController` 메서드는 실패 시 `WifiError(code, message)` raise
- `CommandDispatcher`가 raise된 예외를 catch → `Response(ok=false, error={code, message})` 송신
- nmcli 호출 실패 (exit code != 0) → `INTERNAL_ERROR` 또는 stderr에서 코드 추출 (`WIFI_AUTH_FAILED` 등)
- D-Bus 시그널 실패 → 로그만 남기고 서비스 계속 동작
- Bluetooth 연결 끊김 → SppServer가 자동으로 다음 연결 대기 (재시작 필요 없음)

### 11.2 Android 측

- 모든 Repository 메서드는 `Result<T>` 반환
- 타임아웃 (응답 없음) → `Result.failure(TimeoutException)` → ViewModel이 사용자에게 안내
- BT 끊김 → `BluetoothSppClient.state = Reconnecting`, 자동 재연결
- 권한 부족 (BLUETOOTH_CONNECT, BLUETOOTH_SCAN) → 권한 요청 화면으로 navigate

---

## 12. 검증 체크리스트

### 12.1 RPI 측
- [ ] `python3 -m py_compile` 모든 .py 파일 통과
- [ ] `bash -n install.sh` 문법 통과
- [ ] `pytest rpi_service/tests/` 통과 (단위 테스트)
- [ ] `install.sh --help` 사용법 출력
- [ ] `install.sh` 실행 후 systemd 서비스 active 상태

### 12.2 Android 측
- [ ] Gradle 빌드 (`./gradlew assembleDebug`) 성공
- [ ] AndroidManifest 권한 명시 (BLUETOOTH_CONNECT, BLUETOOTH_SCAN)
- [ ] 4개 화면이 NavGraph에서 도달 가능
- [ ] Material 3 Dynamic Color 적용
- [ ] Edge-to-edge 처리 (`enableEdgeToEdge()`)
- [ ] 한국어 / 영어 strings.xml 분리

### 12.3 통합
- [ ] RPI에서 메시지 모델 ↔ Android 메시지 모델 필드 100% 일치
- [ ] 11개 명령 + heartbeat 모두 양측에 구현됨
- [ ] 6개 이벤트 모두 양측에 매핑됨
- [ ] 10개 에러 코드 모두 양측에 정의됨

---

## 13. 참고

- Bookworm은 NetworkManager 기본 사용
- `nmcli` 명령은 root 권한 필요 → systemd 서비스가 root로 실행
- BlueZ D-Bus Profile API 등록은 `/org/bluez/SerialPort` 같은 임의 경로에 Profile 객체 등록 후 `org.bluez.ProfileManager1.RegisterProfile` 호출
- SPP UUID는 `00001101-0000-1000-8000-00805F9B34FB` (불변)
- Bluetooth Classic은 안드로이드의 `BluetoothSocket.createRfcommSocketToServiceRecord(SPP_UUID)` 사용
- Galaxy S25 Ultra는 Android 15 (One UI 7), Bluetooth 5.4 — SPP backward compatible

---

**문서 끝.** 구현 플랜은 `2026-04-25-rpi-wifi-control-plan.md` 참조.
