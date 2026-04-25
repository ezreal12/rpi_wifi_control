"""SystemController 단위 테스트.

* ``/proc``, ``/sys``, ``/etc/os-release`` 파일은 ``monkeypatch`` 로
  ``Path.read_text`` 를 가로채는 대신, 모듈 내 ``_read_text_safe`` 헬퍼를
  monkeypatch 한다 (가장 단순/명확).
* 외부 명령(``vcgencmd``, ``nmcli``, ``bluetoothctl``) 은 ``SystemController._run``
  을 mock 하여 (rc, stdout, stderr) 시퀀스를 반환.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from rpi_wifi_control import system_controller as sc  # noqa: E402
from rpi_wifi_control.system_controller import (  # noqa: E402
    SystemController,
    _split_terse,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

class FakeRun:
    """``SystemController._run`` 대체. 입력 cmd[0] 에 따라 응답 매핑."""

    def __init__(self, mapping: dict[str, list[tuple[int, str, str]]]):
        # 키: 실행 파일 basename. 값: 응답 시퀀스.
        self._mapping: dict[str, list[tuple[int, str, str]]] = {
            k: list(v) for k, v in mapping.items()
        }
        self.calls: list[tuple[tuple[str, ...], float]] = []

    async def __call__(self, cmd, timeout: float = 5.0):
        self.calls.append((tuple(cmd), timeout))
        # basename 매칭
        binary = Path(cmd[0]).name if cmd else ""
        if binary not in self._mapping or not self._mapping[binary]:
            # 모르는 명령 / 응답 소진 → 빈 결과
            return -1, "", "no fake response"
        return self._mapping[binary].pop(0)


def _make_controller(mapping: dict[str, list[tuple[int, str, str]]]) -> tuple[SystemController, FakeRun]:
    ctrl = SystemController(service_version="0.1.0-test")
    fake = FakeRun(mapping)
    ctrl._run = fake  # type: ignore[assignment]
    return ctrl, fake


# ---------------------------------------------------------------------------
# _split_terse (system_controller 내 복제판도 동일 동작)
# ---------------------------------------------------------------------------

class TestSplitTerseSystemController:
    def test_basic(self):
        assert _split_terse("a:b:c") == ["a", "b", "c"]

    def test_escaped_colon(self):
        assert _split_terse(r"a\:b:c") == ["a:b", "c"]


# ---------------------------------------------------------------------------
# get_sys_info
# ---------------------------------------------------------------------------

class TestSystemControllerSysInfo:
    async def test_get_sys_info_reads_files(self, monkeypatch):
        # 파일 헬퍼 monkeypatch
        file_map = {
            sc._PROC_MODEL: "Raspberry Pi 5 Model B Rev 1.0",
            sc._OS_RELEASE: (
                'PRETTY_NAME="Raspberry Pi OS 12 (bookworm)"\n'
                'NAME="Raspberry Pi OS"\n'
                'VERSION_ID="12"\n'
            ),
            sc._PROC_UPTIME: "86400.42 12345.67",
            sc._THERMAL_ZONE: "42300",  # 42.3 C
        }
        # MAC 주소 파일도 매핑
        wlan_mac_path = Path("/sys/class/net/wlan0/address")
        eth_mac_path = Path("/sys/class/net/eth0/address")
        file_map[wlan_mac_path] = "dc:a6:32:11:11:11"
        file_map[eth_mac_path] = "dc:a6:32:22:22:22"

        def fake_read_text_safe(path):
            return file_map.get(path)

        monkeypatch.setattr(sc, "_read_text_safe", fake_read_text_safe)
        # vcgencmd 가 없는 경우를 시뮬레이트하기 위해 shutil.which 도 None 반환
        monkeypatch.setattr(sc.shutil, "which", lambda name: None)
        # hostname / kernel 은 그대로 사용

        ctrl = SystemController(service_version="0.9.9")
        # _run 이 사용될 일이 없도록 빈 mapping
        ctrl._run = FakeRun({})  # type: ignore[assignment]

        info = await ctrl.get_sys_info()
        assert info["model"] == "Raspberry Pi 5 Model B Rev 1.0"
        assert info["os"] == "Raspberry Pi OS 12 (bookworm)"
        assert info["uptime_seconds"] == 86400
        assert info["cpu_temp_c"] == 42.3
        assert info["mac_wlan0"] == "DC:A6:32:11:11:11"
        assert info["mac_eth0"] == "DC:A6:32:22:22:22"
        assert info["service_version"] == "0.9.9"
        # hostname / kernel 은 실제 시스템 값
        assert isinstance(info["hostname"], str) and info["hostname"]
        assert isinstance(info["kernel"], str)

    async def test_cpu_temp_fallback_to_thermal_zone(self, monkeypatch):
        """vcgencmd 없으면 /sys 에서 읽기."""
        file_map = {
            sc._PROC_MODEL: "Raspberry Pi 4 Model B",
            sc._OS_RELEASE: 'PRETTY_NAME="OS"\n',
            sc._PROC_UPTIME: "100.0",
            sc._THERMAL_ZONE: "55700",
        }
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: file_map.get(p))
        monkeypatch.setattr(sc.shutil, "which", lambda name: None)
        ctrl = SystemController()
        ctrl._run = FakeRun({})  # type: ignore[assignment]
        info = await ctrl.get_sys_info()
        assert info["cpu_temp_c"] == 55.7

    async def test_cpu_temp_via_vcgencmd(self, monkeypatch):
        """vcgencmd 가 있으면 그것을 사용."""
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: None)
        monkeypatch.setattr(sc.shutil, "which", lambda name: "/usr/bin/vcgencmd" if name == "vcgencmd" else None)
        ctrl = SystemController()
        ctrl._run = FakeRun({"vcgencmd": [(0, "temp=49.8'C\n", "")]})  # type: ignore[assignment]
        info = await ctrl.get_sys_info()
        assert info["cpu_temp_c"] == 49.8

    async def test_cpu_temp_zero_when_all_fail(self, monkeypatch):
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: None)
        monkeypatch.setattr(sc.shutil, "which", lambda name: None)
        ctrl = SystemController()
        ctrl._run = FakeRun({})  # type: ignore[assignment]
        info = await ctrl.get_sys_info()
        assert info["cpu_temp_c"] == 0.0

    async def test_uptime_zero_when_unreadable(self, monkeypatch):
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: None)
        monkeypatch.setattr(sc.shutil, "which", lambda name: None)
        ctrl = SystemController()
        ctrl._run = FakeRun({})  # type: ignore[assignment]
        info = await ctrl.get_sys_info()
        assert info["uptime_seconds"] == 0

    async def test_mac_omitted_when_iface_absent(self, monkeypatch):
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: None)
        monkeypatch.setattr(sc.shutil, "which", lambda name: None)
        ctrl = SystemController()
        ctrl._run = FakeRun({})  # type: ignore[assignment]
        info = await ctrl.get_sys_info()
        assert "mac_wlan0" not in info
        assert "mac_eth0" not in info


# ---------------------------------------------------------------------------
# get_net_status
# ---------------------------------------------------------------------------

class TestSystemControllerNetStatus:
    async def test_get_net_status_structure(self, monkeypatch):
        # 이더넷: nmcli 활성 + IP + speed/duplex from /sys
        # 블루투스: bluetoothctl show
        # WiFi 라디오: nmcli radio wifi
        nmcli_responses = [
            # c show --active
            (0, "Wired1:eth0:802-3-ethernet:activated\n", ""),
            # device show eth0 (IP4.ADDRESS)
            (0, "IP4.ADDRESS[1]:192.168.0.10/24\n", ""),
            # radio wifi
            (0, "enabled\n", ""),
        ]
        bluetoothctl_responses = [
            # show
            (
                0,
                "Controller AA:BB:CC:DD:EE:FF (public)\n"
                "Powered: yes\n"
                "Discoverable: yes\n"
                "Alias: RPi-WiFi-Control\n",
                "",
            ),
            # devices Connected
            (0, "Device 11:22:33:44:55:66 Galaxy S25 Ultra\n", ""),
        ]

        # /sys speed/duplex
        sys_files = {
            Path("/sys/class/net/eth0/speed"): "1000",
            Path("/sys/class/net/eth0/duplex"): "full",
        }
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: sys_files.get(p))
        monkeypatch.setattr(sc.shutil, "which", lambda name: f"/usr/bin/{name}")

        ctrl, _ = _make_controller({
            "nmcli": nmcli_responses,
            "bluetoothctl": bluetoothctl_responses,
        })
        net = await ctrl.get_net_status()
        eth = net["ethernet"]
        assert eth["connected"] is True
        assert eth["interface"] == "eth0"
        assert eth["ip"] == "192.168.0.10"
        assert eth["speed_mbps"] == 1000
        assert eth["duplex"] == "full"

        bt = net["bluetooth"]
        assert bt["powered"] is True
        assert bt["discoverable"] is True
        assert bt["address"] == "AA:BB:CC:DD:EE:FF"
        assert bt["alias"] == "RPi-WiFi-Control"
        assert bt["connected_device"] == "Galaxy S25 Ultra"

        wifi = net["wifi"]
        assert wifi["radio"] == "on"
        assert wifi["interface"] == "wlan0"

    async def test_ethernet_disconnected(self, monkeypatch):
        nmcli_responses = [
            # c show --active : 활성 ethernet 없음 (wifi 만)
            (0, "HomeWiFi:wlan0:802-11-wireless:activated\n", ""),
            # radio wifi (no ethernet 단계 건너뜀, 그래도 wifi radio 는 호출)
            (0, "disabled\n", ""),
        ]
        # eth0 디렉토리 존재 시뮬레이트: 실제 시스템 path 라 monkeypatch 어려움.
        # 따라서 _read_text_safe 만 mock 하고 Path.exists 는 그대로 둔다.
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: None)
        monkeypatch.setattr(sc.shutil, "which", lambda name: None)  # bluetoothctl 없음

        ctrl, _ = _make_controller({"nmcli": nmcli_responses})
        net = await ctrl.get_net_status()
        eth = net["ethernet"]
        assert eth["connected"] is False
        # interface 는 시스템에 eth0 가 있으면 "eth0", 없으면 None.
        # 시스템 의존이므로 단지 키가 존재하는지만 확인.
        assert "interface" in eth
        # 블루투스 없음 → 기본 dict
        bt = net["bluetooth"]
        assert bt["powered"] is False
        # WiFi
        assert net["wifi"]["radio"] == "off"

    async def test_wifi_radio_off(self, monkeypatch):
        """nmcli radio wifi → disabled."""
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: None)
        monkeypatch.setattr(sc.shutil, "which", lambda name: None)
        ctrl, _ = _make_controller({
            "nmcli": [
                # c show --active: empty
                (0, "", ""),
                # radio wifi
                (0, "disabled\n", ""),
            ],
        })
        net = await ctrl.get_net_status()
        assert net["wifi"]["radio"] == "off"


# ---------------------------------------------------------------------------
# reboot / shutdown
# ---------------------------------------------------------------------------

class TestSystemControllerPower:
    async def test_reboot_schedules_task(self, monkeypatch):
        """reboot 은 즉시 반환하고 background task 를 만든다."""
        import asyncio

        called: list[tuple[int, str]] = []

        async def fake_delayed_power(delay, action):
            called.append((delay, action))

        ctrl = SystemController()
        # _delayed_power 를 그대로 두고 task 만 만들지 않도록 패치.
        monkeypatch.setattr(ctrl, "_delayed_power", fake_delayed_power)
        await ctrl.reboot(delay_seconds=0)
        # task 가 실행될 시간을 한 번 양보
        await asyncio.sleep(0)
        # 한 번 더 양보 (task 시작 보장)
        for _ in range(3):
            await asyncio.sleep(0)
        assert called == [(0, "reboot")]

    async def test_shutdown_schedules_task(self, monkeypatch):
        import asyncio

        called: list[tuple[int, str]] = []

        async def fake_delayed_power(delay, action):
            called.append((delay, action))

        ctrl = SystemController()
        monkeypatch.setattr(ctrl, "_delayed_power", fake_delayed_power)
        await ctrl.shutdown(delay_seconds=0)
        for _ in range(3):
            await asyncio.sleep(0)
        assert called == [(0, "poweroff")]

    async def test_delayed_power_calls_systemctl(self, monkeypatch):
        """systemctl 이 성공하면 그 즉시 종료 (다음 fallback 호출 안 됨)."""
        monkeypatch.setattr(sc.shutil, "which", lambda name: f"/usr/bin/{name}")
        ctrl, fake = _make_controller({
            "systemctl": [(0, "", "")],
        })
        await ctrl._delayed_power(0, "reboot")
        # systemctl 만 한 번 호출됨
        binaries = [Path(c[0][0]).name for c in fake.calls]
        assert binaries == ["systemctl"]

    async def test_delayed_power_falls_back_to_reboot(self, monkeypatch):
        """systemctl 실패 시 reboot 명령 사용."""
        monkeypatch.setattr(sc.shutil, "which", lambda name: f"/usr/bin/{name}")
        ctrl, fake = _make_controller({
            "systemctl": [(1, "", "fail")],
            "reboot": [(0, "", "")],
        })
        await ctrl._delayed_power(0, "reboot")
        binaries = [Path(c[0][0]).name for c in fake.calls]
        assert binaries == ["systemctl", "reboot"]


# ---------------------------------------------------------------------------
# parse_os_release
# ---------------------------------------------------------------------------

class TestParseOsRelease:
    def test_quoted_values(self, monkeypatch):
        monkeypatch.setattr(
            sc,
            "_read_text_safe",
            lambda p: 'PRETTY_NAME="Raspberry Pi OS 12 (bookworm)"\nVERSION_ID="12"\n',
        )
        d = sc._parse_os_release()
        assert d["PRETTY_NAME"] == "Raspberry Pi OS 12 (bookworm)"
        assert d["VERSION_ID"] == "12"

    def test_empty_when_unreadable(self, monkeypatch):
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: None)
        assert sc._parse_os_release() == {}

    def test_skips_comments(self, monkeypatch):
        monkeypatch.setattr(
            sc,
            "_read_text_safe",
            lambda p: "# comment\nNAME=Foo\nbroken-line\n",
        )
        d = sc._parse_os_release()
        assert d.get("NAME") == "Foo"


# ---------------------------------------------------------------------------
# read_iface_mac
# ---------------------------------------------------------------------------

class TestReadIfaceMac:
    def test_uppercase(self, monkeypatch):
        monkeypatch.setattr(
            sc, "_read_text_safe", lambda p: "dc:a6:32:aa:bb:cc"
        )
        assert sc._read_iface_mac("wlan0") == "DC:A6:32:AA:BB:CC"

    def test_none_when_missing(self, monkeypatch):
        monkeypatch.setattr(sc, "_read_text_safe", lambda p: None)
        assert sc._read_iface_mac("wlan0") is None
