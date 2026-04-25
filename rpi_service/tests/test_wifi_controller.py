"""WifiController 단위 테스트.

실제 nmcli 호출 없이 ``WifiController._nmcli`` (subprocess 헬퍼) 를 mock 하여
출력 파싱과 에러 매핑 로직을 검증한다.

각 테스트는 ``FakeNmcli`` 로 ``_nmcli`` 의 (rc, stdout, stderr) 반환값을
호출 순서별로 지정한다. nmcli 호출 순서가 결정적이므로 사전 등록한
응답을 차례로 반환한다.

실제 nmcli ``-t`` 출력에서 값에 포함된 ``:`` / ``\\`` 는 ``\\:`` / ``\\\\``
로 escape 되므로, 테스트 데이터도 동일한 형태를 사용한다 (timestamp 등).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# src/ 를 PYTHONPATH 에 추가 (pytest 실행 환경에 따라 누락 가능).
_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from rpi_wifi_control.wifi_controller import (  # noqa: E402
    WifiController,
    WifiError,
    _split_terse,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

class FakeNmcli:
    """``WifiController._nmcli`` 대체 callable.

    호출 시점마다 사전 등록된 응답을 차례로 반환한다.
    호출 인자는 ``self.calls`` 에 누적된다.
    """

    def __init__(self, responses: list[tuple[int, str, str]]):
        self._responses = list(responses)
        self.calls: list[tuple[tuple[str, ...], float]] = []

    async def __call__(self, *args: str, timeout: float = 15.0):
        self.calls.append((tuple(args), timeout))
        if not self._responses:
            raise AssertionError(
                f"FakeNmcli: unexpected extra call args={args}"
            )
        return self._responses.pop(0)


def _make_controller(responses: list[tuple[int, str, str]]) -> tuple[WifiController, FakeNmcli]:
    ctrl = WifiController(iface="wlan0")
    fake = FakeNmcli(responses)
    ctrl._nmcli = fake  # type: ignore[assignment]
    return ctrl, fake


# ---------------------------------------------------------------------------
# _split_terse
# ---------------------------------------------------------------------------

class TestSplitTerse:
    def test_simple(self):
        assert _split_terse("a:b:c") == ["a", "b", "c"]

    def test_escaped_colon(self):
        # SSID 에 ':' 가 들어 있는 경우
        assert _split_terse(r"my\:ssid:78:WPA2") == ["my:ssid", "78", "WPA2"]

    def test_escaped_backslash(self):
        assert _split_terse(r"a\\b:c") == [r"a\b", "c"]

    def test_empty_field(self):
        # IN-USE 비어있는 경우
        assert _split_terse("HomeWiFi:78:WPA2:") == ["HomeWiFi", "78", "WPA2", ""]

    def test_leading_empty(self):
        # hidden network: SSID 비어있음
        assert _split_terse(":25:--:") == ["", "25", "--", ""]


# ---------------------------------------------------------------------------
# scan
# ---------------------------------------------------------------------------

class TestWifiControllerScan:
    async def test_scan_parses_nmcli_output(self):
        # 응답 순서:
        #   1) rescan (성공)
        #   2) wifi list
        #   3) list_profiles -> nmcli c show
        #   4) (no profiles: wifi 802-11-wireless 없음 가정)
        responses = [
            (0, "", ""),  # rescan
            (
                0,
                "HomeWiFi:78:WPA2:*\nCafe5G:42:WPA3:\n",
                "",
            ),
            (0, "Wired1:abc:802-3-ethernet:no:\n", ""),  # c show
            (0, "", ""),  # c show --active
        ]
        ctrl, fake = _make_controller(responses)
        result = await ctrl.scan()
        assert len(result) == 2
        # signal 강한 순으로 정렬됨
        assert result[0]["ssid"] == "HomeWiFi"
        assert result[0]["signal"] == 78
        assert result[0]["security"] == "WPA2"
        assert result[0]["known"] is False  # 저장된 wifi 프로필 없음
        assert result[1]["ssid"] == "Cafe5G"
        assert result[1]["signal"] == 42
        # rescan 호출됨
        assert fake.calls[0][0] == ("dev", "wifi", "rescan")

    async def test_scan_empty_ssid_filtered(self):
        responses = [
            (0, "", ""),  # rescan
            (
                0,
                # 빈 SSID(hidden) 한 줄, 정상 SSID 한 줄
                ":25:--:\nHomeWiFi:65:WPA2:\n",
                "",
            ),
            (0, "", ""),  # c show (no profiles)
            (0, "", ""),  # c show --active
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.scan()
        assert len(result) == 1
        assert result[0]["ssid"] == "HomeWiFi"

    async def test_scan_dedups_same_ssid_keep_strongest(self):
        responses = [
            (0, "", ""),  # rescan
            (
                0,
                "HomeWiFi:65:WPA2:\nHomeWiFi:78:WPA2:*\nHomeWiFi:50:WPA2:\n",
                "",
            ),
            (0, "", ""),  # c show
            (0, "", ""),  # c show --active
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.scan()
        assert len(result) == 1
        assert result[0]["signal"] == 78  # 가장 높은 값

    async def test_scan_marks_known_profiles(self):
        responses = [
            (0, "", ""),  # rescan
            (
                0,
                "HomeWiFi:78:WPA2:*\nUnknown:30:WPA2:\n",
                "",
            ),
            # c show: wifi 프로필 1개 (timestamp 는 escape 된 ':' 포함)
            (
                0,
                r"HomeWiFi:abc-uuid:802-11-wireless:yes:Sat 25 Apr 2026 08\:30\:00 AM KST" + "\n"
                "Wired:def-uuid:802-3-ethernet:no:\n",
                "",
            ),
            (0, "", ""),  # c show --active
            # _profile_ssid for HomeWiFi
            (0, "802-11-wireless.ssid:HomeWiFi\n", ""),
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.scan()
        names = {e["ssid"]: e for e in result}
        assert names["HomeWiFi"]["known"] is True
        assert names["Unknown"]["known"] is False

    async def test_scan_rescan_failure_continues(self):
        """rescan 이 실패해도 wifi list 는 계속 호출되어야 한다."""
        responses = [
            (1, "", "rescan failed"),  # rescan failed
            (0, "HomeWiFi:78:WPA2:*\n", ""),  # wifi list still works
            (0, "", ""),  # c show
            (0, "", ""),  # c show --active
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.scan()
        assert len(result) == 1

    async def test_scan_list_failure_raises(self):
        responses = [
            (0, "", ""),  # rescan
            (1, "", "wifi list failed"),  # wifi list rc != 0
        ]
        ctrl, _ = _make_controller(responses)
        with pytest.raises(WifiError) as exc:
            await ctrl.scan()
        assert exc.value.code == "INTERNAL_ERROR"

    async def test_scan_handles_escaped_colon_in_ssid(self):
        responses = [
            (0, "", ""),  # rescan
            (
                0,
                r"my\:ssid:78:WPA2:" + "\n",
                "",
            ),
            (0, "", ""),  # c show
            (0, "", ""),  # c show --active
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.scan()
        assert len(result) == 1
        assert result[0]["ssid"] == "my:ssid"


# ---------------------------------------------------------------------------
# connect_new
# ---------------------------------------------------------------------------

class TestWifiControllerConnect:
    async def test_connect_success(self):
        responses = [
            (0, "Device 'wlan0' successfully activated", ""),  # connect
            (0, "IP4.ADDRESS[1]:192.168.1.42/24\n", ""),  # device show
        ]
        ctrl, fake = _make_controller(responses)
        result = await ctrl.connect_new("HomeWiFi", "secret123")
        assert result["ssid"] == "HomeWiFi"
        assert result["ip"] == "192.168.1.42"
        assert result["profile_id"] == "HomeWiFi"
        # 첫 호출은 connect 명령
        first_args = fake.calls[0][0]
        assert "connect" in first_args
        assert "HomeWiFi" in first_args
        assert "secret123" in first_args

    async def test_connect_with_hidden(self):
        responses = [
            (0, "Device 'wlan0' successfully activated", ""),
            (0, "IP4.ADDRESS[1]:10.0.0.5/24\n", ""),
        ]
        ctrl, fake = _make_controller(responses)
        await ctrl.connect_new("Hidden1", "pw", hidden=True)
        assert "hidden" in fake.calls[0][0]
        assert "yes" in fake.calls[0][0]

    async def test_connect_auth_failure_exit4(self):
        responses = [
            (4, "", "Error: secrets were required, but not provided\n"),
        ]
        ctrl, _ = _make_controller(responses)
        with pytest.raises(WifiError) as exc:
            await ctrl.connect_new("HomeWiFi", "wrongpass")
        assert exc.value.code == "WIFI_AUTH_FAILED"

    async def test_connect_timeout_exit6(self):
        responses = [
            (6, "", "Error: timeout\n"),
        ]
        ctrl, _ = _make_controller(responses)
        with pytest.raises(WifiError) as exc:
            await ctrl.connect_new("HomeWiFi", "pw")
        assert exc.value.code == "WIFI_TIMEOUT"

    async def test_connect_other_failure_internal_error(self):
        responses = [
            (1, "", "Error: connection failed for unknown reason\n"),
        ]
        ctrl, _ = _make_controller(responses)
        with pytest.raises(WifiError) as exc:
            await ctrl.connect_new("HomeWiFi", "pw")
        assert exc.value.code == "INTERNAL_ERROR"

    async def test_connect_missing_ssid_raises(self):
        ctrl, _ = _make_controller([])
        with pytest.raises(WifiError) as exc:
            await ctrl.connect_new("", "pw")
        assert exc.value.code == "MISSING_FIELD"


# ---------------------------------------------------------------------------
# list_profiles
# ---------------------------------------------------------------------------

class TestWifiControllerProfiles:
    async def test_list_profiles_filters_wifi_only(self):
        # 실제 nmcli -t 의 timestamp 는 ':' 를 '\:' 로 escape 한다.
        responses = [
            # c show: 2 wifi + 1 ethernet
            (
                0,
                r"HomeWiFi:abc:802-11-wireless:yes:Sat 25 Apr 2026 08\:30\:00 AM KST" + "\n"
                + r"Office:def:802-11-wireless:yes:Wed 22 Apr 2026 02\:15\:00 PM KST" + "\n"
                + "Wired1:ghi:802-3-ethernet:no:\n",
                "",
            ),
            # c show --active : HomeWiFi 만 active
            (0, "HomeWiFi\n", ""),
            # _profile_ssid: HomeWiFi
            (0, "802-11-wireless.ssid:HomeWiFi\n", ""),
            # _profile_ssid: Office
            (0, "802-11-wireless.ssid:Office\n", ""),
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.list_profiles()
        assert len(result) == 2
        by_id = {p["id"]: p for p in result}
        assert by_id["HomeWiFi"]["active"] is True
        assert by_id["HomeWiFi"]["ssid"] == "HomeWiFi"
        assert by_id["HomeWiFi"]["autoconnect"] is True
        # split_terse 가 escape 를 풀어주므로 ':' 그대로 복원된다.
        assert by_id["HomeWiFi"]["last_connected"] == "Sat 25 Apr 2026 08:30:00 AM KST"
        assert by_id["Office"]["active"] is False
        assert by_id["Office"]["autoconnect"] is True

    async def test_list_profiles_no_wifi(self):
        responses = [
            (0, "Wired1:abc:802-3-ethernet:no:\n", ""),
            (0, "", ""),  # c show --active
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.list_profiles()
        assert result == []

    async def test_list_profiles_internal_error(self):
        responses = [
            (1, "", "permission denied"),
        ]
        ctrl, _ = _make_controller(responses)
        with pytest.raises(WifiError) as exc:
            await ctrl.list_profiles()
        assert exc.value.code == "INTERNAL_ERROR"


# ---------------------------------------------------------------------------
# switch_profile / forget_profile / disconnect / set_radio
# ---------------------------------------------------------------------------

class TestWifiControllerSwitchProfile:
    async def test_switch_profile_success(self):
        responses = [
            (0, "", ""),  # c up
            (0, "802-11-wireless.ssid:Office\n", ""),  # _profile_ssid
            (0, "IP4.ADDRESS[1]:10.0.0.5/24\n", ""),  # device show
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.switch_profile("Office")
        assert result["ssid"] == "Office"
        assert result["ip"] == "10.0.0.5"

    async def test_switch_profile_not_found(self):
        responses = [
            (1, "", "Error: unknown connection 'Foo'.\n"),
        ]
        ctrl, _ = _make_controller(responses)
        with pytest.raises(WifiError) as exc:
            await ctrl.switch_profile("Foo")
        assert exc.value.code == "PROFILE_NOT_FOUND"

    async def test_switch_profile_missing_id(self):
        ctrl, _ = _make_controller([])
        with pytest.raises(WifiError) as exc:
            await ctrl.switch_profile("")
        assert exc.value.code == "MISSING_FIELD"


class TestWifiControllerForgetProfile:
    async def test_forget_profile_success(self):
        responses = [(0, "Connection deleted", "")]
        ctrl, _ = _make_controller(responses)
        await ctrl.forget_profile("OldWiFi")  # no exception

    async def test_forget_profile_not_found(self):
        responses = [(1, "", "Error: unknown connection 'OldWiFi'.\n")]
        ctrl, _ = _make_controller(responses)
        with pytest.raises(WifiError) as exc:
            await ctrl.forget_profile("OldWiFi")
        assert exc.value.code == "PROFILE_NOT_FOUND"


class TestWifiControllerDisconnect:
    async def test_disconnect_success(self):
        responses = [(0, "", "")]
        ctrl, _ = _make_controller(responses)
        await ctrl.disconnect()  # no exception

    async def test_disconnect_already_disconnected(self):
        responses = [(1, "", "Device 'wlan0' is not active")]
        ctrl, _ = _make_controller(responses)
        # 이미 연결 안 됨도 성공으로 간주
        await ctrl.disconnect()

    async def test_disconnect_internal_error(self):
        responses = [(1, "", "some unknown error")]
        ctrl, _ = _make_controller(responses)
        with pytest.raises(WifiError) as exc:
            await ctrl.disconnect()
        assert exc.value.code == "INTERNAL_ERROR"


class TestWifiControllerSetRadio:
    async def test_set_radio_on(self):
        responses = [
            (0, "", ""),  # radio wifi on
            (0, "enabled\n", ""),  # radio wifi
        ]
        ctrl, fake = _make_controller(responses)
        result = await ctrl.set_radio(True)
        assert result is True
        assert fake.calls[0][0] == ("radio", "wifi", "on")

    async def test_set_radio_off(self):
        responses = [
            (0, "", ""),
            (0, "disabled\n", ""),
        ]
        ctrl, fake = _make_controller(responses)
        result = await ctrl.set_radio(False)
        assert result is False
        assert fake.calls[0][0] == ("radio", "wifi", "off")

    async def test_set_radio_failure(self):
        responses = [(1, "", "permission denied")]
        ctrl, _ = _make_controller(responses)
        with pytest.raises(WifiError) as exc:
            await ctrl.set_radio(True)
        assert exc.value.code == "INTERNAL_ERROR"


# ---------------------------------------------------------------------------
# get_status
# ---------------------------------------------------------------------------

class TestWifiControllerStatus:
    async def test_status_disconnected_no_active(self):
        responses = [
            # c show --active : 빈 결과
            (0, "", ""),
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.get_status()
        assert result == {"connected": False}

    async def test_status_disconnected_no_wifi(self):
        responses = [
            # c show --active : ethernet 만 활성, wifi 없음
            (0, "Wired:eth0:802-3-ethernet:activated\n", ""),
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.get_status()
        assert result == {"connected": False}

    async def test_status_connected_full(self):
        responses = [
            # c show --active
            (0, "HomeWiFi:wlan0:802-11-wireless:activated\n", ""),
            # wifi list (IN-USE,SSID,SIGNAL,SECURITY)
            (0, "*:HomeWiFi:78:WPA2\n :Cafe5G:42:WPA3\n", ""),
            # device show (IP4.ADDRESS,IP4.GATEWAY)
            (
                0,
                "IP4.ADDRESS[1]:192.168.1.42/24\nIP4.GATEWAY:192.168.1.1\n",
                "",
            ),
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.get_status()
        assert result["connected"] is True
        assert result["ssid"] == "HomeWiFi"
        assert result["signal"] == 78
        assert result["ip"] == "192.168.1.42"
        assert result["gateway"] == "192.168.1.1"
        assert result["security"] == "WPA2"

    async def test_status_connected_no_signal_info(self):
        """wifi list 가 IN-USE 마커를 못 찾는 경우, 활성 connection 이름을 SSID 로 폴백."""
        responses = [
            (0, "HomeWiFi:wlan0:802-11-wireless:activated\n", ""),
            # wifi list with no IN-USE
            (0, " :HomeWiFi:78:WPA2\n", ""),
            (0, "IP4.ADDRESS[1]:192.168.1.42/24\n", ""),
        ]
        ctrl, _ = _make_controller(responses)
        result = await ctrl.get_status()
        assert result["connected"] is True
        assert result["ssid"] == "HomeWiFi"


# ---------------------------------------------------------------------------
# _classify_connect_error 단위 검증
# ---------------------------------------------------------------------------

class TestClassifyConnectError:
    def test_exit4_with_secret_keyword(self):
        from rpi_wifi_control.wifi_controller import _classify_connect_error

        e = _classify_connect_error(4, "Error: Secrets were required, but not provided")
        assert e.code == "WIFI_AUTH_FAILED"

    def test_exit6_timeout(self):
        from rpi_wifi_control.wifi_controller import _classify_connect_error

        e = _classify_connect_error(6, "Error: connection activation timeout")
        assert e.code == "WIFI_TIMEOUT"

    def test_unknown_ssid(self):
        from rpi_wifi_control.wifi_controller import _classify_connect_error

        e = _classify_connect_error(10, "Error: No network with SSID 'Foo' found.")
        assert e.code == "WIFI_TIMEOUT"

    def test_general_failure(self):
        from rpi_wifi_control.wifi_controller import _classify_connect_error

        e = _classify_connect_error(2, "Error: weird internal error")
        assert e.code == "INTERNAL_ERROR"
