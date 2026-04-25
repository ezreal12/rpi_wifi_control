# RPi WiFi Control over Bluetooth

안드로이드 앱(Galaxy S25 Ultra)에서 라즈베리파이 4/5의 WiFi 연결을 **Classic Bluetooth (SPP/RFCOMM)** 로 제어하는 풀스택 프로젝트.

- **헤드리스 RPi 초기 프로비저닝** — 모니터 없이 안드로이드 폰만으로 WiFi 설정
- **운영 중 WiFi 변경** — 다른 네트워크로 즉시 전환
- **프로필 기반 관리** — 저장된 WiFi 프로필 목록 조회 / 활성화 / 삭제
- **시스템 정보 조회 + 재부팅/종료**
- **이더넷·블루투스·WiFi 라디오 상태 통합 조회**

---

## 디렉토리 구조

```
.
├── CLAUDE.md                         # 에이전트용 프로젝트 규칙
├── README.md                         # 이 파일
├── docs/
│   └── plans/
│       ├── 2026-04-25-rpi-wifi-control-design.md   # 전체 설계 명세
│       └── 2026-04-25-rpi-wifi-control-plan.md     # 구현 플랜
├── install.sh                        # RPi 측 단일 bash 설치 스크립트
├── systemd/
│   └── rpi-wifi-control.service      # systemd unit
├── rpi_service/                      # RPi 측 Python 서비스
│   ├── pyproject.toml
│   ├── src/rpi_wifi_control/         # 12 모듈 (메시지/WiFi/시스템/SPP/이벤트/메인 등)
│   └── tests/                        # 144 unit tests
└── android_app/                      # 안드로이드 앱 (Kotlin + Jetpack Compose)
    ├── settings.gradle.kts
    ├── build.gradle.kts
    └── app/
        ├── build.gradle.kts
        └── src/main/
            ├── AndroidManifest.xml
            ├── java/com/example/rpiwifictrl/
            │   ├── App.kt, MainActivity.kt
            │   ├── di/AppModule.kt
            │   ├── data/                 # BluetoothSppClient, WifiControlRepository, Messages
            │   └── ui/                    # 4 화면 + ViewModel + Navigation + Theme
            └── res/                       # values{,-ko}/strings, themes, colors
```

---

## 빠른 시작

### 1. 라즈베리파이 측 (RPi 4 또는 5, Raspberry Pi OS Bookworm 64-bit)

```bash
# 이 저장소를 RPi에 복사 후
cd rpi_wifi_control
sudo bash install.sh
```

설치 스크립트가 자동으로:
1. 사전 점검 (RPi 모델, OS, 64-bit, 인터넷)
2. 시스템 패키지 설치 (`bluez`, `python3-dbus`, `python3-gi`, `network-manager`, ...)
3. `/opt/rpi-wifi-control/` 에 애플리케이션 배치
4. Bluetooth 활성화 + alias = `RPi-WiFi-Control` + 영구 discoverable
5. systemd 서비스 등록 + 자동 시작
6. 사후 검증 + Bluetooth MAC 출력

### 옵션

```bash
sudo bash install.sh --uninstall          # 완전 제거
sudo bash install.sh --reinstall          # 재설치
sudo bash install.sh --bt-name "거실RPi"  # Bluetooth alias 커스터마이즈
sudo bash install.sh --no-enable          # systemd auto-start 비활성화
sudo bash install.sh --help
```

### 서비스 운용

```bash
# 상태 확인
sudo systemctl status rpi-wifi-control

# 로그
sudo journalctl -u rpi-wifi-control -f

# 재시작
sudo systemctl restart rpi-wifi-control

# 중지
sudo systemctl stop rpi-wifi-control
```

### 2. 안드로이드 측 (Galaxy S25 Ultra / Android 12+)

1. 시스템 설정 → 블루투스 → "RPi-WiFi-Control" 검색 → **페어링**
2. RPi WiFi Control 앱 실행
3. 페어링된 디바이스 목록에서 RPi 선택
4. Dashboard → WiFi 관리 → 새 SSID 연결 / 프로필 전환 / 등

#### 빌드 (Android Studio)

- `android_app/` 을 Android Studio에서 열기
- minSdk = 31 (Android 12), targetSdk = 35 (Android 15, S25 Ultra)
- compileSdk = 35
- Kotlin 2.0.21 + Jetpack Compose + Material 3 + Hilt

---

## 통신 프로토콜 요약

- **물리 계층**: Bluetooth Classic (RFCOMM) over SPP UUID `00001101-0000-1000-8000-00805F9B34FB`
- **인코딩**: NDJSON (한 줄 = 한 JSON 메시지, `\n` 구분)
- **패턴**: Request/Response (id 매칭) + Server Events (자발적 push)

### 명령 카탈로그 (13개)

| 명령 | 설명 |
|---|---|
| `STATUS` | 현재 WiFi 연결 정보 |
| `SCAN` | 주변 WiFi 스캔 |
| `CONNECT_NEW` | 새 SSID에 연결 (프로필 자동 생성) |
| `LIST_PROFILES` | 저장된 WiFi 프로필 목록 |
| `SWITCH_PROFILE` | 저장된 프로필 활성화 |
| `FORGET_PROFILE` | 프로필 삭제 |
| `DISCONNECT` | 현재 WiFi 연결 해제 |
| `RADIO` | WiFi 라디오 on/off |
| `SYS_INFO` | 시스템 정보 (모델, hostname, CPU 온도, uptime, MAC) |
| `NET_STATUS` | 이더넷 + 블루투스 + WiFi 라디오 통합 상태 |
| `REBOOT` | 재부팅 (5초 후 실행, `confirm:true` 필요) |
| `SHUTDOWN` | 종료 (5초 후 실행, `confirm:true` 필요) |
| `PING` | Heartbeat (10초 간격 자동 송신) |

### 이벤트 카탈로그 (6개)

| 이벤트 | 트리거 |
|---|---|
| `WIFI_CONNECTING` | 연결 시도 시작 |
| `WIFI_CONNECTED` | 연결 완료 |
| `WIFI_DISCONNECTED` | 연결 해제 (사용자/원격/실패) |
| `WIFI_RECONNECTED` | 재연결 성공 |
| `SIGNAL_CHANGED` | 신호 강도 5%↑ 변화 (최소 30초 간격) |
| `BYE` | 서비스 곧 종료 (REBOOT/SHUTDOWN 직전) |

전체 명세는 [`docs/plans/2026-04-25-rpi-wifi-control-design.md`](docs/plans/2026-04-25-rpi-wifi-control-design.md) 참조.

---

## 개발

### RPi 측 단위 테스트

```bash
cd rpi_service
python3 -m venv .venv && source .venv/bin/activate
pip install pytest pytest-asyncio
PYTHONPATH=src pytest tests/ -v
```

현재 144개 테스트 모두 통과.

### 안드로이드 측 빌드

```bash
cd android_app
./gradlew assembleDebug
```

---

## 주요 결정사항

| 항목 | 결정 |
|---|---|
| 시나리오 | 초기 프로비저닝 + 운영 중 변경 + 프로필 관리 |
| 통신 | Classic Bluetooth (SPP/RFCOMM) — BLE 아님 |
| WiFi 제어 | NetworkManager (`nmcli`, Bookworm 표준) |
| 인증 | 페어링이 곧 인증 (단일 사용자 가정) |
| 클라이언트 정책 | 단일 클라이언트, 직렬 명령 큐 |
| 안드로이드 재연결 | exponential backoff (1s → 60s) + 자동 |
| RPi OS 지원 | Bookworm 64-bit + RPi 4/5만 |
| Android 지원 | minSdk 31 (Android 12), targetSdk 35 (Android 15) |

---

## 라이선스

MIT
