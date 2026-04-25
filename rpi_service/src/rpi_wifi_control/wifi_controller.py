"""WiFi 제어 (nmcli 래퍼).

NetworkManager의 ``nmcli`` CLI를 ``asyncio.create_subprocess_exec``로 호출하여
WiFi 상태 조회/스캔/연결/프로필 관리 기능을 제공한다.

주요 결정사항:
    * ``nmcli -t`` (terse) 출력만 파싱한다. 필드 구분자는 ``:`` 이며,
      값에 ``:`` 또는 ``\\`` 가 들어 있으면 ``\\:`` / ``\\\\`` 로 escape 된다.
      ``--escape no`` 는 사용하지 않는다 (역파싱 모호성 방지).
    * 모든 실패는 :class:`WifiError` 로 통일한다. 호출자(CommandDispatcher) 가
      Response(ok=false, error={code, message})로 변환한다.
    * 실제 nmcli 호출 결과는 환경에 따라 달라지므로 단위 테스트는
      ``_run_nmcli`` 를 mock 하여 stdout 파싱 로직만 검증한다.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
from typing import Sequence

logger = logging.getLogger(__name__)


# nmcli 실행 파일 경로. systemd 환경에서 PATH 가 제한적이므로 절대경로 fallback 을 둔다.
_NMCLI_FALLBACKS: tuple[str, ...] = (
    "/usr/bin/nmcli",
    "/bin/nmcli",
    "/usr/local/bin/nmcli",
)


class WifiError(Exception):
    """WiFi 작업 실패. design.md §4.5 의 error code 와 매핑된다."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def __repr__(self) -> str:  # pragma: no cover - 디버그 출력용
        return f"WifiError(code={self.code!r}, message={self.message!r})"


# ---------------------------------------------------------------------------
# nmcli -t 출력 escape 처리
# ---------------------------------------------------------------------------

def _split_terse(line: str) -> list[str]:
    """``nmcli -t`` 한 줄을 ``:`` 기준으로 split (escape 인지).

    nmcli 가 ``\\`` (값의 ``\\``) 와 ``\\:`` (값의 ``:``) 을 escape 하므로
    역으로 풀어준다. ``--escape no`` 가 아닌 기본 동작을 가정한다.
    """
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
            # 알 수 없는 escape 시 그대로 보존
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


# ---------------------------------------------------------------------------
# 서브프로세스 헬퍼
# ---------------------------------------------------------------------------

def _resolve_nmcli() -> str:
    """nmcli 실행 파일 경로를 찾는다. PATH 가 비어 있어도 동작하도록.

    찾지 못하면 일단 ``"nmcli"`` 를 반환하여 caller 가 실행 시점에
    명확한 ``FileNotFoundError`` 를 받게 한다.
    """
    found = shutil.which("nmcli")
    if found:
        return found
    for cand in _NMCLI_FALLBACKS:
        try:
            # exists 체크는 OSError 없이 안전
            import os
            if os.access(cand, os.X_OK):
                return cand
        except Exception:  # pragma: no cover - 방어적
            continue
    return "nmcli"


async def _run_nmcli(*args: str, timeout: float = 15.0) -> tuple[int, str, str]:
    """nmcli 호출 헬퍼. ``-t`` 옵션을 자동 prepend 한다.

    Args:
        *args: nmcli 에 그대로 넘길 추가 인자.
        timeout: 초 단위 타임아웃. 초과 시 프로세스를 종료하고
            :class:`WifiError` (``WIFI_TIMEOUT``)을 발생.

    Returns:
        (returncode, stdout, stderr) 튜플. stdout/stderr 는 utf-8 디코딩 결과.

    Raises:
        WifiError: 타임아웃 또는 실행 파일 부재 시.
    """
    nmcli = _resolve_nmcli()
    cmd: tuple[str, ...] = (nmcli, "-t", *args)
    logger.debug("nmcli call: %s (timeout=%.1fs)", cmd, timeout)
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as e:
        raise WifiError("INTERNAL_ERROR", f"nmcli not found: {e}") from e
    except PermissionError as e:
        raise WifiError("PERMISSION_DENIED", f"cannot execute nmcli: {e}") from e

    try:
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        try:
            proc.kill()
            await proc.wait()
        except Exception:  # pragma: no cover - cleanup 베스트에포트
            logger.exception("failed to kill nmcli after timeout")
        raise WifiError("WIFI_TIMEOUT", f"nmcli timed out after {timeout}s")

    stdout = stdout_b.decode("utf-8", errors="replace") if stdout_b else ""
    stderr = stderr_b.decode("utf-8", errors="replace") if stderr_b else ""
    rc = proc.returncode if proc.returncode is not None else -1
    logger.debug("nmcli rc=%d stdout=%r stderr=%r", rc, stdout, stderr)
    return rc, stdout, stderr


def _classify_connect_error(rc: int, stderr: str) -> WifiError:
    """``nmcli d wifi connect`` 실패 시 종료 코드/stderr 에서 에러 코드 추정.

    nmcli exit code 매뉴얼 (man nmcli):
        * 0  = 성공
        * 4  = connection activation failed (인증 실패 등)
        * 6  = timeout
        * 그 외 = 일반 실패
    stderr 에 "secrets were required" / "authentication" / "password" 가 있으면
    AUTH 실패로 본다.
    """
    msg = stderr.strip() or f"nmcli exit code {rc}"
    lower = stderr.lower()

    if rc == 6 or "timeout" in lower:
        return WifiError("WIFI_TIMEOUT", "연결 타임아웃")
    if rc == 4:
        # exit 4 는 일반적 활성화 실패. 인증 실패도 여기에 해당.
        if any(k in lower for k in ("secret", "password", "auth", "wpa", "key")):
            return WifiError(
                "WIFI_AUTH_FAILED",
                "비밀번호가 올바르지 않거나 인증 실패",
            )
        return WifiError("WIFI_AUTH_FAILED", "비밀번호가 올바르지 않거나 인증 실패")
    if any(k in lower for k in ("secret", "authentication", "password", "psk")):
        return WifiError("WIFI_AUTH_FAILED", "비밀번호가 올바르지 않거나 인증 실패")
    if "no network with ssid" in lower or "ssid not found" in lower:
        return WifiError("WIFI_TIMEOUT", "지정한 SSID 를 찾을 수 없음")
    return WifiError("INTERNAL_ERROR", msg)


# ---------------------------------------------------------------------------
# WifiController
# ---------------------------------------------------------------------------

class WifiController:
    """NetworkManager 를 nmcli 로 제어하는 컨트롤러.

    모든 메서드는 비동기이며 이벤트 루프에서 호출된다.
    실제 nmcli 호출은 ``_run_nmcli`` 로 위임되므로 단위 테스트에서는
    이 함수를 mock 한다.
    """

    def __init__(self, iface: str = "wlan0"):
        self.iface = iface

    # 테스트가 monkeypatch 하기 쉽도록 인스턴스 메서드로 위임 wrapper 도 둔다.
    async def _nmcli(self, *args: str, timeout: float = 15.0) -> tuple[int, str, str]:
        return await _run_nmcli(*args, timeout=timeout)

    # ------------------------------------------------------------------
    # STATUS
    # ------------------------------------------------------------------
    async def get_status(self) -> dict:
        """현재 인터페이스의 WiFi 연결 상태.

        Returns:
            * 미연결: ``{"connected": False}``
            * 연결: ``{"connected": True, "ssid": ..., "signal": int(0-100),
                     "ip": str, "gateway": str, "security": str}``
        """
        # 1. 활성 연결 정보 (NAME, DEVICE, TYPE, STATE)
        rc, out, err = await self._nmcli(
            "-f", "NAME,DEVICE,TYPE,STATE",
            "c", "show", "--active",
            timeout=5.0,
        )
        if rc != 0:
            logger.warning("nmcli c show --active failed: rc=%d err=%r", rc, err)
            return {"connected": False}

        active_wifi_name: str | None = None
        for line in out.splitlines():
            if not line:
                continue
            parts = _split_terse(line)
            # 형식: NAME:DEVICE:TYPE:STATE
            if len(parts) < 4:
                continue
            name, device, ctype, state = parts[0], parts[1], parts[2], parts[3]
            if ctype == "802-11-wireless" and device == self.iface and state == "activated":
                active_wifi_name = name
                break

        if not active_wifi_name:
            return {"connected": False}

        # 2. SSID + Security 는 wifi list 에서 IN-USE=* 마커로 찾는다.
        ssid: str | None = None
        signal: int | None = None
        security: str | None = None
        rc2, out2, _ = await self._nmcli(
            "-f", "IN-USE,SSID,SIGNAL,SECURITY",
            "dev", "wifi", "list",
            "ifname", self.iface,
            timeout=5.0,
        )
        if rc2 == 0:
            for line in out2.splitlines():
                if not line:
                    continue
                parts = _split_terse(line)
                if len(parts) < 4:
                    continue
                in_use, s, sig, sec = parts[0], parts[1], parts[2], parts[3]
                if in_use.strip() == "*":
                    ssid = s or None
                    try:
                        signal = int(sig) if sig else None
                    except ValueError:
                        signal = None
                    security = sec or "--"
                    break

        # IN-USE 마커가 없는 경우 (rare) 활성 connection name 을 fallback 으로 사용.
        if ssid is None:
            ssid = active_wifi_name

        # 3. IP / gateway 는 device show
        ip_addr: str | None = None
        gateway: str | None = None
        rc3, out3, _ = await self._nmcli(
            "-f", "IP4.ADDRESS,IP4.GATEWAY",
            "device", "show", self.iface,
            timeout=5.0,
        )
        if rc3 == 0:
            for line in out3.splitlines():
                if not line:
                    continue
                # 형식: KEY:VALUE — split_terse 로 KEY 와 VALUE 분리.
                parts = _split_terse(line)
                if len(parts) < 2:
                    continue
                key = parts[0]
                # device show 의 IP4.ADDRESS[1] 는 "192.168.1.42/24" 형식.
                value = ":".join(parts[1:]) if len(parts) > 2 else parts[1]
                if key.startswith("IP4.ADDRESS"):
                    if value:
                        ip_addr = value.split("/", 1)[0]
                elif key == "IP4.GATEWAY":
                    if value:
                        gateway = value

        result: dict = {"connected": True, "ssid": ssid}
        if signal is not None:
            result["signal"] = signal
        if ip_addr:
            result["ip"] = ip_addr
        if gateway:
            result["gateway"] = gateway
        if security:
            result["security"] = security
        return result

    # ------------------------------------------------------------------
    # SCAN
    # ------------------------------------------------------------------
    async def scan(self) -> list[dict]:
        """주변 WiFi 네트워크 스캔.

        Returns:
            list of ``{"ssid", "signal", "security", "known"}``.

        rescan 명령은 실패 무시 (이미 진행 중일 수 있음).
        """
        # 1. rescan 시도 (실패 무시)
        try:
            await self._nmcli("dev", "wifi", "rescan", timeout=10.0)
        except WifiError as e:
            # 타임아웃/에러 무시. 기존 캐시 결과로 계속.
            logger.debug("rescan ignored: %s", e.message)

        # 2. wifi list 조회
        rc, out, err = await self._nmcli(
            "-f", "SSID,SIGNAL,SECURITY,IN-USE",
            "dev", "wifi", "list",
            timeout=10.0,
        )
        if rc != 0:
            raise WifiError("INTERNAL_ERROR", f"wifi list failed: {err.strip() or rc}")

        # 3. 알려진 프로필 SSID 집합 (저장된 wifi 프로필)
        known_ssids = await self._known_wifi_ssids()

        best_by_ssid: dict[str, dict] = {}
        for line in out.splitlines():
            if not line:
                continue
            parts = _split_terse(line)
            if len(parts) < 3:
                continue
            ssid = parts[0]
            sig_raw = parts[1]
            sec = parts[2]
            # IN-USE 는 4번째 컬럼 (있을 수도, 없을 수도)
            if not ssid:
                continue  # hidden / 빈 SSID 제외
            try:
                signal = int(sig_raw) if sig_raw else 0
            except ValueError:
                signal = 0
            entry = {
                "ssid": ssid,
                "signal": max(0, min(100, signal)),
                "security": sec or "--",
                "known": ssid in known_ssids,
            }
            existing = best_by_ssid.get(ssid)
            if existing is None or entry["signal"] > existing["signal"]:
                best_by_ssid[ssid] = entry

        # signal 강한 순 정렬
        return sorted(best_by_ssid.values(), key=lambda e: -e["signal"])

    async def _known_wifi_ssids(self) -> set[str]:
        """저장된 wifi 프로필의 SSID 집합 (대소문자 구분)."""
        try:
            profiles = await self.list_profiles()
        except WifiError:
            return set()
        return {p["ssid"] for p in profiles if p.get("ssid")}

    # ------------------------------------------------------------------
    # CONNECT_NEW
    # ------------------------------------------------------------------
    async def connect_new(
        self,
        ssid: str,
        password: str,
        hidden: bool = False,
    ) -> dict:
        """새 SSID 에 연결 (프로필 자동 생성).

        Returns:
            ``{"ssid", "ip", "profile_id"}``

        Raises:
            WifiError: 인증 실패(``WIFI_AUTH_FAILED``), 타임아웃(``WIFI_TIMEOUT``)
                또는 그 외 실패(``INTERNAL_ERROR``).
        """
        if not ssid:
            raise WifiError("MISSING_FIELD", "ssid is required")

        args: list[str] = ["d", "wifi", "connect", ssid, "password", password]
        if hidden:
            args += ["hidden", "yes"]
        # 인터페이스 명시. 멀티 어댑터 환경 대비.
        args += ["ifname", self.iface]

        rc, _out, err = await self._nmcli(*args, timeout=30.0)
        if rc != 0:
            raise _classify_connect_error(rc, err)

        # 성공 후 IP 조회
        ip_addr: str | None = None
        rc2, out2, _ = await self._nmcli(
            "-f", "IP4.ADDRESS",
            "device", "show", self.iface,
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
                        ip_addr = val.split("/", 1)[0]
                        break

        return {
            "ssid": ssid,
            "ip": ip_addr or "",
            "profile_id": ssid,  # nmcli 가 SSID 와 동일한 이름의 프로필 생성
        }

    # ------------------------------------------------------------------
    # LIST_PROFILES
    # ------------------------------------------------------------------
    async def list_profiles(self) -> list[dict]:
        """저장된 WiFi 프로필 목록.

        TYPE=802-11-wireless 만 필터링.
        active 여부는 별도 조회로 교차 검사.
        """
        rc, out, err = await self._nmcli(
            "-f", "NAME,UUID,TYPE,AUTOCONNECT,TIMESTAMP-REAL",
            "c", "show",
            timeout=5.0,
        )
        if rc != 0:
            raise WifiError("INTERNAL_ERROR", f"c show failed: {err.strip() or rc}")

        # active 프로필 이름 집합
        active_names: set[str] = set()
        rc2, out2, _ = await self._nmcli(
            "-f", "NAME",
            "c", "show", "--active",
            timeout=5.0,
        )
        if rc2 == 0:
            for line in out2.splitlines():
                if line:
                    parts = _split_terse(line)
                    if parts and parts[0]:
                        active_names.add(parts[0])

        profiles: list[dict] = []
        for line in out.splitlines():
            if not line:
                continue
            parts = _split_terse(line)
            if len(parts) < 4:
                continue
            name, _uuid, ctype, autoc = parts[0], parts[1], parts[2], parts[3]
            if ctype != "802-11-wireless":
                continue
            timestamp = parts[4] if len(parts) >= 5 else ""

            # SSID 는 별도 조회 (nmcli c show <NAME>의 802-11-wireless.ssid)
            ssid = await self._profile_ssid(name)

            entry: dict = {
                "id": name,
                "ssid": ssid or name,
                "active": name in active_names,
                "autoconnect": autoc.lower() == "yes",
            }
            if timestamp:
                entry["last_connected"] = timestamp
            profiles.append(entry)
        return profiles

    async def _profile_ssid(self, name: str) -> str | None:
        """프로필의 802-11-wireless.ssid 속성 조회."""
        rc, out, _ = await self._nmcli(
            "-f", "802-11-wireless.ssid",
            "c", "show", name,
            timeout=5.0,
        )
        if rc != 0:
            return None
        for line in out.splitlines():
            if not line:
                continue
            parts = _split_terse(line)
            if len(parts) < 2:
                continue
            if parts[0] == "802-11-wireless.ssid":
                # 값에 ":" 가 있을 수 있으므로 join.
                value = ":".join(parts[1:]) if len(parts) > 2 else parts[1]
                value = value.strip()
                if value and value != "--":
                    return value
                return None
        return None

    # ------------------------------------------------------------------
    # SWITCH_PROFILE
    # ------------------------------------------------------------------
    async def switch_profile(self, profile_id: str) -> dict:
        """저장된 프로필 활성화. ``nmcli c up <NAME>``.

        Returns:
            ``{"ssid", "ip"}``

        Raises:
            WifiError: PROFILE_NOT_FOUND, INTERNAL_ERROR.
        """
        if not profile_id:
            raise WifiError("MISSING_FIELD", "profile_id is required")

        rc, _out, err = await self._nmcli("c", "up", profile_id, timeout=30.0)
        if rc != 0:
            lower = err.lower()
            if "unknown connection" in lower or "not found" in lower or "no such" in lower:
                raise WifiError(
                    "PROFILE_NOT_FOUND",
                    f"프로필을 찾을 수 없음: {profile_id}",
                )
            if "timeout" in lower or rc == 6:
                raise WifiError("WIFI_TIMEOUT", "연결 타임아웃")
            raise WifiError("INTERNAL_ERROR", err.strip() or f"exit code {rc}")

        ssid = await self._profile_ssid(profile_id) or profile_id
        ip_addr = ""
        rc2, out2, _ = await self._nmcli(
            "-f", "IP4.ADDRESS",
            "device", "show", self.iface,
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
                        ip_addr = val.split("/", 1)[0]
                        break
        return {"ssid": ssid, "ip": ip_addr}

    # ------------------------------------------------------------------
    # FORGET_PROFILE
    # ------------------------------------------------------------------
    async def forget_profile(self, profile_id: str) -> None:
        """``nmcli c delete <NAME>``."""
        if not profile_id:
            raise WifiError("MISSING_FIELD", "profile_id is required")

        rc, _out, err = await self._nmcli("c", "delete", profile_id, timeout=5.0)
        if rc != 0:
            lower = err.lower()
            if "unknown" in lower or "not found" in lower or "no such" in lower:
                raise WifiError(
                    "PROFILE_NOT_FOUND",
                    f"프로필을 찾을 수 없음: {profile_id}",
                )
            raise WifiError("INTERNAL_ERROR", err.strip() or f"exit code {rc}")

    # ------------------------------------------------------------------
    # DISCONNECT
    # ------------------------------------------------------------------
    async def disconnect(self) -> None:
        """현재 인터페이스의 WiFi 연결 해제. 프로필은 유지된다."""
        rc, _out, err = await self._nmcli(
            "d", "disconnect", self.iface,
            timeout=5.0,
        )
        # 이미 연결이 없을 때 nmcli 가 비-0 코드를 반환할 수 있음. 그래도
        # "이미 연결 안 됨"은 성공으로 간주.
        if rc != 0:
            lower = err.lower()
            if "not active" in lower or "not connected" in lower or "is not" in lower:
                return
            raise WifiError("INTERNAL_ERROR", err.strip() or f"exit code {rc}")

    # ------------------------------------------------------------------
    # RADIO
    # ------------------------------------------------------------------
    async def set_radio(self, on: bool) -> bool:
        """WiFi 라디오 on/off. 적용 후 상태를 반환."""
        rc, _out, err = await self._nmcli(
            "radio", "wifi", "on" if on else "off",
            timeout=5.0,
        )
        if rc != 0:
            raise WifiError("INTERNAL_ERROR", err.strip() or f"radio set failed rc={rc}")
        # 적용 후 상태 조회
        rc2, out2, _ = await self._nmcli("radio", "wifi", timeout=5.0)
        if rc2 != 0:
            return on
        line = out2.strip().splitlines()[0] if out2.strip() else ""
        return line.strip().lower() == "enabled"


__all__: Sequence[str] = ("WifiController", "WifiError")
