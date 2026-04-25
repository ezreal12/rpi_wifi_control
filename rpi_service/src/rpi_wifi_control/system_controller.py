"""시스템 정보 + 재부팅/종료 + 이더넷·블루투스 상태 조회.

* 가능한 한 ``/proc``, ``/sys`` 파일과 ``platform``, ``socket`` 표준 모듈을
  사용한다 (외부 의존성 0).
* CPU 온도는 1) ``vcgencmd measure_temp`` 2) ``/sys/class/thermal/thermal_zone0/temp``
  순으로 시도한다.
* 이더넷/Bluetooth 상태는 ``nmcli`` 와 ``bluetoothctl`` 출력 파싱으로 조회.
* reboot/shutdown 은 ``asyncio.create_task`` 로 delay 후 실제 호출.
  실제 호출은 ``systemctl`` (preferred) → ``reboot``/``poweroff`` 순서.
"""

from __future__ import annotations

import asyncio
import logging
import os
import platform
import shutil
import socket
from pathlib import Path
from typing import Sequence

logger = logging.getLogger(__name__)


_PROC_UPTIME = Path("/proc/uptime")
_PROC_MODEL = Path("/proc/device-tree/model")
_OS_RELEASE = Path("/etc/os-release")
_THERMAL_ZONE = Path("/sys/class/thermal/thermal_zone0/temp")


# ---------------------------------------------------------------------------
# 헬퍼
# ---------------------------------------------------------------------------

def _read_text_safe(path: Path) -> str | None:
    """파일을 텍스트로 읽되 모든 예외를 흡수하고 None 반환."""
    try:
        # /proc/device-tree/model 은 trailing NUL 이 있을 수 있다.
        return path.read_text(encoding="utf-8", errors="replace").rstrip("\x00").strip()
    except (FileNotFoundError, PermissionError, OSError) as e:
        logger.debug("read %s failed: %s", path, e)
        return None


async def _run(cmd: Sequence[str], timeout: float = 5.0) -> tuple[int, str, str]:
    """일반 subprocess 헬퍼. (rc, stdout, stderr)."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except (FileNotFoundError, PermissionError) as e:
        logger.debug("spawn %s failed: %s", cmd[0], e)
        return -1, "", str(e)
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        try:
            proc.kill()
            await proc.wait()
        except Exception:  # pragma: no cover
            pass
        return -1, "", "timeout"
    return (
        proc.returncode if proc.returncode is not None else -1,
        stdout.decode("utf-8", errors="replace") if stdout else "",
        stderr.decode("utf-8", errors="replace") if stderr else "",
    )


def _read_iface_mac(iface: str) -> str | None:
    """``/sys/class/net/<iface>/address`` 에서 MAC 주소 읽기."""
    path = Path(f"/sys/class/net/{iface}/address")
    text = _read_text_safe(path)
    if not text:
        return None
    # 형식: "DC:A6:32:XX:XX:XX"
    return text.upper()


def _parse_os_release() -> dict[str, str]:
    """``/etc/os-release`` 파싱."""
    text = _read_text_safe(_OS_RELEASE)
    result: dict[str, str] = {}
    if not text:
        return result
    for line in text.splitlines():
        if "=" not in line or line.startswith("#"):
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        # 따옴표 제거
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
            v = v[1:-1]
        result[k.strip()] = v
    return result


# ---------------------------------------------------------------------------
# SystemController
# ---------------------------------------------------------------------------

class SystemController:
    """RPi 시스템 정보 + 전원 제어 + 네트워크 상태."""

    def __init__(self, service_version: str = "0.1.0"):
        self.service_version = service_version

    # 테스트가 monkeypatch 하기 쉽도록 obj 메서드로 한 번 더 wrap 한다.
    async def _run(self, cmd: Sequence[str], timeout: float = 5.0) -> tuple[int, str, str]:
        return await _run(cmd, timeout=timeout)

    # ------------------------------------------------------------------
    # SYS_INFO
    # ------------------------------------------------------------------
    async def get_sys_info(self) -> dict:
        """design.md §4.3.9 응답 데이터.

        Returns:
            dict: hostname, model, os, kernel, cpu_temp_c, uptime_seconds,
                  mac_wlan0?, mac_eth0?, service_version
        """
        hostname = socket.gethostname()

        # model
        model = _read_text_safe(_PROC_MODEL) or platform.machine() or "unknown"

        # os
        os_release = _parse_os_release()
        os_name = (
            os_release.get("PRETTY_NAME")
            or os_release.get("NAME")
            or platform.system()
            or "unknown"
        )

        # kernel
        kernel = platform.release() or "unknown"

        # cpu_temp_c
        cpu_temp = await self._read_cpu_temp_c()

        # uptime
        uptime_seconds = self._read_uptime_seconds()

        info: dict = {
            "hostname": hostname,
            "model": model,
            "os": os_name,
            "kernel": kernel,
            "cpu_temp_c": cpu_temp,
            "uptime_seconds": uptime_seconds,
            "service_version": self.service_version,
        }

        mac_wlan = _read_iface_mac("wlan0")
        if mac_wlan:
            info["mac_wlan0"] = mac_wlan
        mac_eth = _read_iface_mac("eth0")
        if mac_eth:
            info["mac_eth0"] = mac_eth
        return info

    async def _read_cpu_temp_c(self) -> float:
        """vcgencmd → /sys 순서로 CPU 온도 읽기. 실패 시 0.0."""
        # 1. vcgencmd
        if shutil.which("vcgencmd"):
            rc, out, _ = await self._run(["vcgencmd", "measure_temp"], timeout=2.0)
            if rc == 0 and out:
                # 형식: "temp=42.3'C"
                line = out.strip()
                try:
                    val = line.split("=", 1)[1]
                    val = val.split("'", 1)[0]
                    return round(float(val), 1)
                except (IndexError, ValueError):
                    pass

        # 2. /sys/class/thermal/thermal_zone0/temp (밀리도)
        text = _read_text_safe(_THERMAL_ZONE)
        if text:
            try:
                return round(int(text) / 1000.0, 1)
            except ValueError:
                pass
        return 0.0

    def _read_uptime_seconds(self) -> int:
        """/proc/uptime 첫 번째 값 (정수)."""
        text = _read_text_safe(_PROC_UPTIME)
        if not text:
            return 0
        try:
            return int(float(text.split()[0]))
        except (IndexError, ValueError):
            return 0

    # ------------------------------------------------------------------
    # NET_STATUS
    # ------------------------------------------------------------------
    async def get_net_status(self) -> dict:
        """design.md §4.3.11 응답 데이터.

        Returns:
            dict: ethernet, bluetooth, wifi 세 섹션.
        """
        ethernet = await self._get_ethernet_status()
        bluetooth = await self._get_bluetooth_status()
        wifi = await self._get_wifi_radio_status()
        return {"ethernet": ethernet, "bluetooth": bluetooth, "wifi": wifi}

    async def _get_ethernet_status(self) -> dict:
        """nmcli 활성 connection 중 802-3-ethernet 찾고, /sys 에서 speed/duplex 보강."""
        result: dict = {"connected": False, "interface": None}
        rc, out, _ = await self._run(
            ["nmcli", "-t", "-f", "NAME,DEVICE,TYPE,STATE", "c", "show", "--active"],
            timeout=5.0,
        )
        eth_iface: str | None = None
        if rc == 0:
            for line in out.splitlines():
                if not line:
                    continue
                # split with escape (terse)
                parts = _split_terse(line)
                if len(parts) < 4:
                    continue
                _name, device, ctype, state = parts[0], parts[1], parts[2], parts[3]
                if ctype == "802-3-ethernet" and state == "activated":
                    eth_iface = device
                    break

        if not eth_iface:
            # 활성화된 이더넷 connection 이 없으면 wired 인터페이스 후보(eth0)를 사용
            if Path("/sys/class/net/eth0").exists():
                result["interface"] = "eth0"
            return result

        result = {"connected": True, "interface": eth_iface}

        # IP
        rc2, out2, _ = await self._run(
            ["nmcli", "-t", "-f", "IP4.ADDRESS", "device", "show", eth_iface],
            timeout=5.0,
        )
        if rc2 == 0:
            for line in out2.splitlines():
                if not line:
                    continue
                parts = _split_terse(line)
                if len(parts) < 2:
                    continue
                if parts[0].startswith("IP4.ADDRESS"):
                    val = ":".join(parts[1:]) if len(parts) > 2 else parts[1]
                    if val:
                        result["ip"] = val.split("/", 1)[0]
                        break

        # speed / duplex from /sys
        speed_text = _read_text_safe(Path(f"/sys/class/net/{eth_iface}/speed"))
        if speed_text:
            try:
                speed = int(speed_text)
                if speed > 0:
                    result["speed_mbps"] = speed
            except ValueError:
                pass
        duplex = _read_text_safe(Path(f"/sys/class/net/{eth_iface}/duplex"))
        if duplex and duplex in {"full", "half"}:
            result["duplex"] = duplex
        return result

    async def _get_bluetooth_status(self) -> dict:
        """``bluetoothctl show`` 출력을 파싱."""
        result: dict = {
            "powered": False,
            "discoverable": False,
            "address": None,
        }
        if not shutil.which("bluetoothctl"):
            return result
        rc, out, _ = await self._run(["bluetoothctl", "show"], timeout=3.0)
        if rc != 0 or not out:
            return result

        alias: str | None = None
        for raw in out.splitlines():
            line = raw.strip()
            if line.startswith("Controller "):
                # "Controller XX:XX:XX:XX:XX:XX (public)"
                parts = line.split()
                if len(parts) >= 2:
                    result["address"] = parts[1]
            elif line.startswith("Powered:"):
                result["powered"] = line.endswith("yes")
            elif line.startswith("Discoverable:"):
                result["discoverable"] = line.endswith("yes")
            elif line.startswith("Alias:"):
                alias = line[len("Alias:"):].strip()
            elif line.startswith("Name:") and not alias:
                alias = line[len("Name:"):].strip()
        if alias:
            result["alias"] = alias

        # 연결된 디바이스 (간단히 bluetoothctl devices Connected 로 조회)
        rc2, out2, _ = await self._run(
            ["bluetoothctl", "devices", "Connected"], timeout=3.0
        )
        if rc2 == 0 and out2:
            for raw in out2.splitlines():
                line = raw.strip()
                if line.startswith("Device "):
                    parts = line.split(maxsplit=2)
                    if len(parts) >= 3:
                        result["connected_device"] = parts[2]
                        break
        return result

    async def _get_wifi_radio_status(self) -> dict:
        """nmcli radio wifi → 'enabled' / 'disabled'."""
        rc, out, _ = await self._run(
            ["nmcli", "-t", "radio", "wifi"], timeout=3.0
        )
        radio = "off"
        if rc == 0 and out:
            line = out.strip().splitlines()[0] if out.strip() else ""
            radio = "on" if line.strip().lower() == "enabled" else "off"
        return {"radio": radio, "interface": "wlan0"}

    # ------------------------------------------------------------------
    # REBOOT / SHUTDOWN
    # ------------------------------------------------------------------
    async def reboot(self, delay_seconds: int = 5) -> None:
        """delay 후 시스템 재부팅. 즉시 반환 (asyncio.create_task)."""
        asyncio.create_task(self._delayed_power(delay_seconds, "reboot"))

    async def shutdown(self, delay_seconds: int = 5) -> None:
        """delay 후 시스템 종료."""
        asyncio.create_task(self._delayed_power(delay_seconds, "poweroff"))

    async def _delayed_power(self, delay: int, action: str) -> None:
        """``action`` ∈ {"reboot", "poweroff"}.

        sleep 중 캔슬되면 그대로 종료. 실제 명령 실행 실패는 로그만.
        """
        try:
            await asyncio.sleep(max(0, delay))
        except asyncio.CancelledError:  # pragma: no cover
            return

        # systemctl 우선, 그 다음 reboot/poweroff 직접 호출.
        cmds: list[list[str]] = []
        systemctl = shutil.which("systemctl") or "/bin/systemctl"
        cmds.append([systemctl, action])
        if action == "reboot":
            cmds.append([shutil.which("reboot") or "/sbin/reboot"])
        else:
            cmds.append([shutil.which("poweroff") or "/sbin/poweroff"])

        for cmd in cmds:
            if not cmd[0]:
                continue
            rc, _out, err = await self._run(cmd, timeout=10.0)
            if rc == 0:
                return
            logger.warning("%s failed: rc=%d err=%r", " ".join(cmd), rc, err)
        logger.error("all power-off attempts failed for action=%s", action)


# ---------------------------------------------------------------------------
# nmcli -t escape 처리 (wifi_controller.py 와 동일 로직). 순환 import 회피용 복제.
# ---------------------------------------------------------------------------

def _split_terse(line: str) -> list[str]:
    """``nmcli -t`` 한 줄을 ``:`` 구분으로 split (escape 인지)."""
    fields: list[str] = []
    cur: list[str] = []
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            nxt = line[i + 1]
            if nxt == ":" or nxt == "\\":
                cur.append(nxt)
                i += 2
                continue
            cur.append(ch)
            i += 1
            continue
        if ch == ":":
            fields.append("".join(cur))
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    fields.append("".join(cur))
    return fields


__all__: Sequence[str] = ("SystemController",)
