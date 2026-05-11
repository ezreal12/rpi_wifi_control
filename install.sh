#!/usr/bin/env bash
# RPi WiFi Control — 올인원 설치 스크립트
# 대상: NVIDIA Jetson (JetPack / Ubuntu 22.04 Jammy) 또는 라즈베리파이 4/5 + Raspberry Pi OS Bookworm 64-bit
# 사용법: sudo bash install.sh [--uninstall|--reinstall|--no-enable|--bt-name 이름|--help]

set -euo pipefail

# ---------- 전역 상수 ----------
readonly SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
readonly INSTALL_DIR="/opt/rpi-wifi-control"
readonly CONFIG_DIR="/etc/rpi-wifi-control"
readonly CONFIG_FILE="${CONFIG_DIR}/config.yaml"
readonly SERVICE_NAME="rpi-wifi-control.service"
readonly SERVICE_PATH="/etc/systemd/system/${SERVICE_NAME}"
readonly SOURCE_PKG_DIR="${SCRIPT_DIR}/rpi_service/src/rpi_wifi_control"
readonly SOURCE_SERVICE_FILE="${SCRIPT_DIR}/systemd/${SERVICE_NAME}"
readonly BT_MAIN_CONF="/etc/bluetooth/main.conf"
readonly BT_MAIN_CONF_BAK="/etc/bluetooth/main.conf.bak"
# Ubuntu(JetPack)에서 sdptool은 bluez 패키지에 포함되므로 bluez-tools 불필요
readonly REQUIRED_PACKAGES=(
    bluez python3 python3-pip
    python3-dbus python3-gi network-manager rfkill
)

# ---------- ANSI 컬러 ----------
if [[ -t 1 ]]; then
    readonly C_INFO=$'\033[36m' C_OK=$'\033[32m' C_WARN=$'\033[33m'
    readonly C_ERR=$'\033[31m' C_BOLD=$'\033[1m' C_RESET=$'\033[0m'
else
    readonly C_INFO="" C_OK="" C_WARN="" C_ERR="" C_BOLD="" C_RESET=""
fi

# ---------- 옵션 변수 (기본값) ----------
ACTION="install"          # install | uninstall | reinstall
NO_ENABLE=0
BT_ALIAS="Jetson-WiFi-Control"

# ---------- 유틸리티 ----------
log_info()  { echo -e "${C_INFO}[정보]${C_RESET} $*"; }
log_ok()    { echo -e "${C_OK}[성공]${C_RESET} $*"; }
log_warn()  { echo -e "${C_WARN}[경고]${C_RESET} $*" >&2; }
log_err()   { echo -e "${C_ERR}[에러]${C_RESET} $*" >&2; }
log_step()  { echo -e "\n${C_BOLD}${C_INFO}━━ $* ━━${C_RESET}"; }
die()       { log_err "$*"; exit 1; }
require_root() {
    [[ ${EUID} -eq 0 ]] || die "이 스크립트는 root 권한이 필요합니다. 'sudo bash install.sh' 로 실행하세요."
}

# ---------- 사용법 출력 ----------
print_help() {
    cat <<'EOF'
RPi WiFi Control — 설치 스크립트

사용법:
    sudo bash install.sh [옵션]

옵션:
    --uninstall          완전 제거 (서비스 중지/비활성, /opt/rpi-wifi-control,
                         /etc/rpi-wifi-control, systemd unit 삭제)
    --reinstall          기존 설치를 정리한 뒤 재설치
    --no-enable          systemd enable/start 생략 (수동 기동 시)
    --bt-name "이름"     Bluetooth alias 커스터마이즈 (기본: Jetson-WiFi-Control)
    --help               이 도움말을 출력하고 종료

대상 환경:
    • NVIDIA Jetson 시리즈 (JetPack / Ubuntu 22.04 Jammy, aarch64)
    • 라즈베리파이 4 또는 5 (Raspberry Pi OS Bookworm, aarch64)
    • 인터넷 연결 필요 (apt 패키지 다운로드)

설치 위치:
    • 애플리케이션:  /opt/rpi-wifi-control/
    • 설정:          /etc/rpi-wifi-control/config.yaml
    • systemd unit:  /etc/systemd/system/rpi-wifi-control.service

로그 보기:    sudo journalctl -u rpi-wifi-control -f
제거:         sudo bash install.sh --uninstall
EOF
}

# ---------- 옵션 파싱 ----------
parse_args() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --uninstall) ACTION="uninstall"; shift ;;
            --reinstall) ACTION="reinstall"; shift ;;
            --no-enable) NO_ENABLE=1; shift ;;
            --bt-name)
                [[ $# -ge 2 && -n "${2:-}" ]] || die "--bt-name 옵션은 인자(이름)가 필요합니다."
                BT_ALIAS="$2"; shift 2 ;;
            --bt-name=*)
                BT_ALIAS="${1#--bt-name=}"
                [[ -n "${BT_ALIAS}" ]] || die "--bt-name 옵션은 빈 값일 수 없습니다."
                shift ;;
            -h|--help) print_help; exit 0 ;;
            *) log_err "알 수 없는 옵션: $1"; echo; print_help; exit 2 ;;
        esac
    done
}

# ---------- Step 1: 사전 점검 ----------
step1_precheck() {
    log_step "1/7 사전 점검"
    require_root
    log_ok "root 권한 확인"

    # 디바이스 모델 확인 (device-tree/model 끝에 NUL 바이트 있어 tr 로 제거)
    local model_file="/proc/device-tree/model"
    local model=""
    if [[ -r "${model_file}" ]]; then
        model="$(tr -d '\0' < "${model_file}")"
    fi
    if [[ "${model}" =~ "Raspberry Pi 4" || "${model}" =~ "Raspberry Pi 5" ]]; then
        log_ok "RPi 모델 확인: ${model}"
    elif [[ "${model}" =~ "NVIDIA Jetson" || "${model}" =~ "Jetson" ]]; then
        log_ok "Jetson 모델 확인: ${model}"
    elif [[ -n "${model}" ]]; then
        log_warn "미검증 모델: '${model}'. 계속 진행하지만 일부 기능이 동작하지 않을 수 있습니다."
    else
        log_warn "device-tree 모델 정보를 읽을 수 없습니다 (계속 진행)."
    fi

    # OS 코드네임 확인
    local codename=""
    if command -v lsb_release &>/dev/null; then
        codename="$(lsb_release -cs 2>/dev/null || true)"
    fi
    if [[ -z "${codename}" && -r /etc/os-release ]]; then
        # shellcheck disable=SC1091
        codename="$(. /etc/os-release && echo "${VERSION_CODENAME:-}")"
    fi
    case "${codename}" in
        bookworm|trixie)       log_ok "OS 코드네임 확인: ${codename} (Raspberry Pi OS / Debian)" ;;
        jammy|focal|noble)     log_ok "OS 코드네임 확인: ${codename} (Ubuntu / JetPack)" ;;
        *) die "지원하지 않는 OS 코드네임: '${codename:-unknown}'. Raspberry Pi OS Bookworm, Debian Trixie, 또는 Ubuntu Jammy(22.04) 이상이 필요합니다." ;;
    esac

    # 64-bit 확인
    local arch
    arch="$(uname -m)"
    [[ "${arch}" == "aarch64" ]] || die "지원하지 않는 아키텍처: '${arch}'. 64-bit (aarch64) 전용입니다."
    log_ok "아키텍처 확인: ${arch}"

    # 인터넷 연결 (1.1.1.1 ICMP)
    ping -c 1 -W 2 1.1.1.1 &>/dev/null \
        || die "인터넷 연결을 확인할 수 없습니다 (1.1.1.1 ping 실패). 네트워크 설정을 점검하세요."
    log_ok "인터넷 연결 확인"

    # 소스 디렉토리/유닛 파일 존재 확인
    [[ -d "${SOURCE_PKG_DIR}" ]] \
        || die "소스 패키지 디렉토리를 찾을 수 없습니다: ${SOURCE_PKG_DIR}
이 스크립트는 프로젝트 루트(rpi_wifi_control/)에서 실행해야 합니다."
    [[ -f "${SOURCE_SERVICE_FILE}" ]] \
        || die "systemd unit 파일을 찾을 수 없습니다: ${SOURCE_SERVICE_FILE}"
    log_ok "소스 파일 확인: ${SOURCE_PKG_DIR}"
}

# ---------- Step 2: 시스템 패키지 설치 ----------
step2_install_packages() {
    log_step "2/7 시스템 패키지 설치"
    log_info "apt-get update 실행 중..."
    DEBIAN_FRONTEND=noninteractive apt-get update \
        || die "apt-get update 실패. 저장소 설정을 점검하세요."

    log_info "필수 패키지 설치 중: ${REQUIRED_PACKAGES[*]}"
    DEBIAN_FRONTEND=noninteractive apt-get install -y "${REQUIRED_PACKAGES[@]}" \
        || die "apt-get install 실패."
    log_ok "시스템 패키지 설치 완료"
}

# ---------- Step 3: 애플리케이션 배치 ----------
step3_deploy_app() {
    log_step "3/7 애플리케이션 배치"

    # 기존 패키지만 정리 (디렉토리 자체는 유지하여 권한 보존)
    if [[ -d "${INSTALL_DIR}" ]]; then
        log_info "기존 ${INSTALL_DIR} 정리 중..."
        rm -rf "${INSTALL_DIR:?}"/rpi_wifi_control
    else
        mkdir -p "${INSTALL_DIR}"
    fi

    log_info "패키지 복사: ${SOURCE_PKG_DIR} → ${INSTALL_DIR}/rpi_wifi_control"
    cp -r "${SOURCE_PKG_DIR}" "${INSTALL_DIR}/rpi_wifi_control"

    # 권한 설정 (디렉토리 755, 파일 644)
    find "${INSTALL_DIR}" -type d -exec chmod 755 {} +
    find "${INSTALL_DIR}" -type f -exec chmod 644 {} +
    chown -R root:root "${INSTALL_DIR}"
    log_ok "애플리케이션 배치 완료: ${INSTALL_DIR}"

    # 설정 디렉토리/파일 (없을 때만 생성)
    mkdir -p "${CONFIG_DIR}"
    chmod 755 "${CONFIG_DIR}"
    if [[ ! -f "${CONFIG_FILE}" ]]; then
        # WiFi 인터페이스 자동 감지 (wlan0 폴백)
        local wifi_iface
        wifi_iface="$(nmcli -t -f DEVICE,TYPE device 2>/dev/null \
            | grep ':wifi$' | grep -v '^p2p' | head -1 | cut -d: -f1)"
        wifi_iface="${wifi_iface:-wlan0}"
        log_info "WiFi 인터페이스 감지: ${wifi_iface}"

        cat > "${CONFIG_FILE}" <<EOF
# WiFi Control 설정
# 변경 후 'sudo systemctl restart rpi-wifi-control' 으로 재시작하세요.

bt_alias: "${BT_ALIAS}"
log_level: "INFO"
wifi_interface: "${wifi_iface}"
EOF
        chmod 644 "${CONFIG_FILE}"
        log_ok "기본 설정 파일 생성: ${CONFIG_FILE}"
    else
        log_info "설정 파일 이미 존재 (유지): ${CONFIG_FILE}"
    fi
}

# ---------- Step 4: Bluetooth 설정 ----------
step4_configure_bluetooth() {
    log_step "4/7 Bluetooth 설정"

    # 백업 (최초 1회만 — 이미 .bak 있으면 보존)
    if [[ -f "${BT_MAIN_CONF}" && ! -f "${BT_MAIN_CONF_BAK}" ]]; then
        cp -p "${BT_MAIN_CONF}" "${BT_MAIN_CONF_BAK}"
        log_ok "기존 ${BT_MAIN_CONF} 를 ${BT_MAIN_CONF_BAK} 로 백업"
    fi

    apply_bt_main_conf

    # rfkill unblock
    command -v rfkill &>/dev/null \
        && (rfkill unblock bluetooth || log_warn "rfkill unblock bluetooth 실패 (무시)")

    # bluetooth.service 가동 확보
    systemctl enable bluetooth.service &>/dev/null || true
    systemctl restart bluetooth.service || log_warn "bluetooth.service restart 실패 (계속 진행)"

    # bluetoothctl 로 alias / 가시성 / 페어링 가능 설정
    if command -v bluetoothctl &>/dev/null; then
        sleep 1  # bluetoothctl 초기화 대기
        bluetoothctl <<EOF >/dev/null 2>&1 || log_warn "bluetoothctl 명령 일부 실패 (무시 가능)"
power on
discoverable on
pairable on
system-alias ${BT_ALIAS}
EOF
        log_ok "bluetoothctl: power/discoverable/pairable on, alias='${BT_ALIAS}'"
    else
        log_warn "bluetoothctl 명령을 찾을 수 없습니다 — alias 설정 생략"
    fi
}

# /etc/bluetooth/main.conf 의 [General] 섹션에 필요 키 추가/수정 (idempotent)
apply_bt_main_conf() {
    if [[ ! -f "${BT_MAIN_CONF}" ]]; then
        log_warn "${BT_MAIN_CONF} 파일이 없습니다. 새로 생성합니다."
        printf '[General]\n' > "${BT_MAIN_CONF}"
    fi

    local tmp
    tmp="$(mktemp)"
    # awk: [General] 섹션의 Class/DiscoverableTimeout/PairableTimeout/JustWorksRepairing
    # 키 갱신, 없으면 [General] 끝에 추가. 다른 섹션은 그대로 유지.
    # JustWorksRepairing=always — LTK 미스매치 시 자동 재페어링 허용 (헤드리스 안정성).
    awk '
    BEGIN { in_g=0; seen_g=0; hc=0; hd=0; hp=0; hj=0 }
    /^\[/ {
        if (in_g==1) {
            if (!hc) print "Class = 0x000100"
            if (!hd) print "DiscoverableTimeout = 0"
            if (!hp) print "PairableTimeout = 0"
            if (!hj) print "JustWorksRepairing = always"
        }
        in_g = ($0 == "[General]") ? 1 : 0
        if (in_g) seen_g = 1
        print; next
    }
    in_g && /^[[:space:]]*Class[[:space:]]*=/                 { print "Class = 0x000100"; hc=1; next }
    in_g && /^[[:space:]]*DiscoverableTimeout[[:space:]]*=/   { print "DiscoverableTimeout = 0"; hd=1; next }
    in_g && /^[[:space:]]*PairableTimeout[[:space:]]*=/       { print "PairableTimeout = 0"; hp=1; next }
    in_g && /^[[:space:]]*JustWorksRepairing[[:space:]]*=/    { print "JustWorksRepairing = always"; hj=1; next }
    { print }
    END {
        if (in_g==1) {
            if (!hc) print "Class = 0x000100"
            if (!hd) print "DiscoverableTimeout = 0"
            if (!hp) print "PairableTimeout = 0"
            if (!hj) print "JustWorksRepairing = always"
        } else if (seen_g==0) {
            print ""
            print "[General]"
            print "Class = 0x000100"
            print "DiscoverableTimeout = 0"
            print "PairableTimeout = 0"
            print "JustWorksRepairing = always"
        }
    }
    ' "${BT_MAIN_CONF}" > "${tmp}"
    mv "${tmp}" "${BT_MAIN_CONF}"
    chmod 644 "${BT_MAIN_CONF}"
    log_ok "${BT_MAIN_CONF} 업데이트 (Class/DiscoverableTimeout/PairableTimeout/JustWorksRepairing)"
}

# ---------- Step 5: systemd 서비스 등록 ----------
step5_register_systemd() {
    log_step "5/7 systemd 서비스 등록"

    cp "${SOURCE_SERVICE_FILE}" "${SERVICE_PATH}"
    chmod 644 "${SERVICE_PATH}"
    log_ok "unit 파일 설치: ${SERVICE_PATH}"

    systemctl daemon-reload

    if [[ ${NO_ENABLE} -eq 1 ]]; then
        log_warn "--no-enable 지정 — systemd enable/start 건너뜀"
        return 0
    fi

    log_info "서비스 enable + 즉시 시작..."
    systemctl enable --now "${SERVICE_NAME}"

    sleep 5  # 부팅 시간 확보 후 상태 확인
    if systemctl is-active --quiet "${SERVICE_NAME}"; then
        log_ok "${SERVICE_NAME} 활성 상태 (active)"
    else
        log_warn "${SERVICE_NAME} 활성 상태가 아닙니다. 'sudo journalctl -u ${SERVICE_NAME}' 로 로그를 확인하세요."
    fi
}

# ---------- Step 6: 사후 검증 ----------
step6_post_check() {
    log_step "6/7 사후 검증"

    # 서비스 상태
    local active_status="inactive"
    if [[ ${NO_ENABLE} -eq 0 ]]; then
        active_status="$(systemctl is-active "${SERVICE_NAME}" 2>/dev/null || echo 'inactive')"
        log_info "서비스 상태: ${active_status}"
    else
        log_info "서비스 상태: (--no-enable, skipped)"
    fi

    # BT MAC 추출
    local bt_mac="unknown"
    if command -v hciconfig &>/dev/null; then
        bt_mac="$(hciconfig hci0 2>/dev/null | awk '/BD Address/ {print $3; exit}')"
        [[ -z "${bt_mac}" ]] && bt_mac="unknown"
    fi
    log_info "Bluetooth MAC: ${bt_mac}"

    # alias 확인
    local current_alias="${BT_ALIAS}"
    if command -v bluetoothctl &>/dev/null; then
        local alias_line
        alias_line="$(bluetoothctl show 2>/dev/null | awk -F': ' '/Alias:/ {print $2; exit}')"
        [[ -n "${alias_line}" ]] && current_alias="${alias_line}"
    fi
    log_info "Bluetooth Alias: ${current_alias}"

    # py_compile (실패해도 설치는 계속)
    local pkg_dir="${INSTALL_DIR}/rpi_wifi_control"
    if [[ -d "${pkg_dir}" ]] && command -v python3 &>/dev/null; then
        if find "${pkg_dir}" -name "*.py" -print0 2>/dev/null \
            | xargs -0 -r python3 -m py_compile 2>/dev/null; then
            log_ok "Python 모듈 syntax 검증 통과"
        else
            log_warn "일부 Python 모듈 syntax 검증 실패. 'sudo journalctl -u ${SERVICE_NAME}' 로그 확인 필요"
        fi
    fi

    # 결과를 다음 단계에서 사용할 수 있도록 전역 변수에 노출
    POST_BT_MAC="${bt_mac}"
    POST_ALIAS="${current_alias}"
    POST_ACTIVE="${active_status}"
}

# ---------- Step 7: 안내 출력 ----------
step7_print_summary() {
    log_step "7/7 안내"

    local mac="${POST_BT_MAC:-unknown}"
    local alias_v="${POST_ALIAS:-${BT_ALIAS}}"
    local status="${POST_ACTIVE:-unknown}"

    echo
    echo -e "${C_OK}╔══════════════════════════════════════════════╗${C_RESET}"
    echo -e "${C_OK}║      RPi WiFi Control 설치 완료              ║${C_RESET}"
    echo -e "${C_OK}╠══════════════════════════════════════════════╣${C_RESET}"
    printf "${C_OK}║${C_RESET}  Bluetooth MAC: %-29s${C_OK}║${C_RESET}\n" "${mac}"
    printf "${C_OK}║${C_RESET}  Alias:         %-29s${C_OK}║${C_RESET}\n" "${alias_v}"
    printf "${C_OK}║${C_RESET}  서비스 상태:    %-28s${C_OK}║${C_RESET}\n" "${status}"
    echo -e "${C_OK}╚══════════════════════════════════════════════╝${C_RESET}"
    echo
    cat <<EOF
안드로이드 폰에서:
  1. 설정 → 블루투스 켜기
  2. "${alias_v}" 검색 → 페어링
  3. RPi WiFi Control 앱 실행 → 디바이스 선택

유용한 명령:
  로그 보기:      sudo journalctl -u ${SERVICE_NAME} -f
  서비스 상태:    sudo systemctl status ${SERVICE_NAME}
  서비스 재시작:  sudo systemctl restart ${SERVICE_NAME}
  서비스 중지:    sudo systemctl stop ${SERVICE_NAME}
  완전 제거:      sudo bash install.sh --uninstall
EOF
}

# ---------- 제거 (--uninstall) ----------
do_uninstall() {
    log_step "RPi WiFi Control 제거"
    require_root

    # 1. 서비스 stop / disable
    if systemctl list-unit-files 2>/dev/null | grep -q "^${SERVICE_NAME}"; then
        log_info "서비스 중지 중..."
        systemctl stop "${SERVICE_NAME}" 2>/dev/null || true
        systemctl disable "${SERVICE_NAME}" 2>/dev/null || true
        log_ok "서비스 중지/비활성화 완료"
    else
        log_info "${SERVICE_NAME} 가 systemd 에 등록되어 있지 않음 (건너뜀)"
    fi

    # 2. unit 파일 삭제
    if [[ -f "${SERVICE_PATH}" ]]; then
        rm -f "${SERVICE_PATH}"
        log_ok "unit 파일 삭제: ${SERVICE_PATH}"
    fi
    systemctl daemon-reload

    # 3-4. 애플리케이션/설정 디렉토리 삭제
    [[ -d "${INSTALL_DIR}" ]] && { rm -rf "${INSTALL_DIR}"; log_ok "디렉토리 삭제: ${INSTALL_DIR}"; }
    [[ -d "${CONFIG_DIR}"  ]] && { rm -rf "${CONFIG_DIR}";  log_ok "설정 디렉토리 삭제: ${CONFIG_DIR}"; }

    # 5. /etc/bluetooth/main.conf 백업본 복원
    if [[ -f "${BT_MAIN_CONF_BAK}" ]]; then
        cp -p "${BT_MAIN_CONF_BAK}" "${BT_MAIN_CONF}"
        rm -f "${BT_MAIN_CONF_BAK}"
        log_ok "${BT_MAIN_CONF} 백업본 복원 완료"
        systemctl restart bluetooth.service 2>/dev/null || true
    else
        log_info "${BT_MAIN_CONF} 백업본 없음 (그대로 유지)"
    fi

    echo
    log_ok "제거 완료"
}

# ---------- 설치 (전체 7단계) ----------
do_install() {
    log_info "RPi WiFi Control 설치를 시작합니다..."
    log_info "Bluetooth alias: ${BT_ALIAS}"
    [[ ${NO_ENABLE} -eq 1 ]] && log_warn "--no-enable 모드 (서비스 자동 시작 안 함)"

    step1_precheck
    step2_install_packages
    step3_deploy_app
    step4_configure_bluetooth
    step5_register_systemd
    step6_post_check
    step7_print_summary
}

# ---------- 메인 ----------
main() {
    parse_args "$@"
    case "${ACTION}" in
        install)   do_install ;;
        uninstall) do_uninstall ;;
        reinstall) do_uninstall; echo; do_install ;;
        *)         die "알 수 없는 ACTION: ${ACTION}" ;;
    esac
}

main "$@"
