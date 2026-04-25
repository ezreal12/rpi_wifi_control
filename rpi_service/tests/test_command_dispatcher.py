"""command_dispatcher.py 단위 테스트.

테스트 범위:
- decode 실패 시 응답 송신 안 함 (id 모르므로)
- 알 수 없는 명령 → UNKNOWN_COMMAND 응답
- 필수 필드 누락 → MISSING_FIELD 응답
- REBOOT/SHUTDOWN confirm 누락 → CONFIRMATION_REQUIRED 응답
- 정상 명령 dispatch (PING, STATUS 등)
- 핸들러 예외 → INTERNAL_ERROR 응답
- WifiError raise → 해당 code/message 응답
- 직렬 처리 (동시 명령은 순서 보장)
- 타임아웃 → INTERNAL_ERROR 응답
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from rpi_wifi_control.command_dispatcher import CommandDispatcher
from rpi_wifi_control.protocol import (
    ERR_CONFIRMATION_REQUIRED,
    ERR_INTERNAL_ERROR,
    ERR_MISSING_FIELD,
    ERR_UNKNOWN_COMMAND,
)
from rpi_wifi_control.wifi_controller import WifiError


def _make_request(cmd: str, data: dict | None = None, rid: str = "test-id") -> bytes:
    """NDJSON Request 라인 생성."""
    payload: dict[str, Any] = {"type": "request", "id": rid, "cmd": cmd}
    if data is not None:
        payload["data"] = data
    return (json.dumps(payload) + "\n").encode("utf-8")


def _decode_response(line: bytes) -> dict:
    return json.loads(line.decode("utf-8"))


class _Recorder:
    """송신된 라인을 기록하는 send 콜백."""

    def __init__(self) -> None:
        self.lines: list[bytes] = []

    async def __call__(self, line: bytes) -> None:
        self.lines.append(line)

    def responses(self) -> list[dict]:
        return [_decode_response(line) for line in self.lines]


@pytest.fixture
def wifi_mock() -> MagicMock:
    m = MagicMock()
    m.get_status = AsyncMock(return_value={"connected": False})
    m.scan = AsyncMock(return_value=[])
    m.connect_new = AsyncMock(return_value={"ssid": "X", "ip": "1.2.3.4", "profile_id": "X"})
    m.list_profiles = AsyncMock(return_value=[])
    m.switch_profile = AsyncMock(return_value={"ssid": "Y", "ip": "5.6.7.8"})
    m.forget_profile = AsyncMock(return_value=None)
    m.disconnect = AsyncMock(return_value=None)
    m.set_radio = AsyncMock(return_value=True)
    return m


@pytest.fixture
def system_mock() -> MagicMock:
    m = MagicMock()
    m.get_sys_info = AsyncMock(return_value={"hostname": "rpi", "service_version": "0.1.0"})
    m.get_net_status = AsyncMock(return_value={"ethernet": {}, "bluetooth": {}, "wifi": {}})
    m.reboot = AsyncMock(return_value=None)
    m.shutdown = AsyncMock(return_value=None)
    return m


@pytest.fixture
def recorder() -> _Recorder:
    return _Recorder()


@pytest.fixture
async def dispatcher(wifi_mock, system_mock, recorder):
    d = CommandDispatcher(wifi=wifi_mock, system=system_mock, send=recorder)
    await d.start()
    yield d
    await d.stop()


async def _wait_for_response(recorder: _Recorder, timeout: float = 2.0) -> dict:
    """recorder에 응답이 1개 이상 쌓일 때까지 대기."""
    start = time.monotonic()
    while not recorder.lines:
        if time.monotonic() - start > timeout:
            raise asyncio.TimeoutError("response not received")
        await asyncio.sleep(0.01)
    return _decode_response(recorder.lines[0])


# --------------------------------------------------------------------------
# 기본 동작
# --------------------------------------------------------------------------
class TestPingAndBasic:
    @pytest.mark.asyncio
    async def test_ping_returns_pong(self, dispatcher, recorder):
        await dispatcher.handle_line(_make_request("PING"))
        resp = await _wait_for_response(recorder)
        assert resp["type"] == "response"
        assert resp["ok"] is True
        assert resp["data"]["pong"] is True
        assert "server_time" in resp["data"]

    @pytest.mark.asyncio
    async def test_status_calls_wifi(self, dispatcher, wifi_mock, recorder):
        wifi_mock.get_status.return_value = {"connected": True, "ssid": "Home"}
        await dispatcher.handle_line(_make_request("STATUS"))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is True
        assert resp["data"]["connected"] is True
        assert resp["data"]["ssid"] == "Home"
        wifi_mock.get_status.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_scan_wraps_networks(self, dispatcher, wifi_mock, recorder):
        wifi_mock.scan.return_value = [
            {"ssid": "A", "signal": 50, "security": "WPA2", "known": False}
        ]
        await dispatcher.handle_line(_make_request("SCAN"))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is True
        assert "networks" in resp["data"]
        assert resp["data"]["networks"][0]["ssid"] == "A"


# --------------------------------------------------------------------------
# 에러 처리
# --------------------------------------------------------------------------
class TestErrors:
    @pytest.mark.asyncio
    async def test_unknown_command_responds_error(self, dispatcher, recorder):
        await dispatcher.handle_line(_make_request("UNKNOWN_CMD"))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == ERR_UNKNOWN_COMMAND

    @pytest.mark.asyncio
    async def test_invalid_json_no_response(self, dispatcher, recorder):
        # decode 실패 → id 모르므로 응답 없음
        await dispatcher.handle_line(b"not json at all\n")
        await asyncio.sleep(0.05)
        assert recorder.lines == []

    @pytest.mark.asyncio
    async def test_connect_new_missing_ssid(self, dispatcher, recorder):
        await dispatcher.handle_line(
            _make_request("CONNECT_NEW", {"password": "x"}),
        )
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == ERR_MISSING_FIELD
        assert "ssid" in resp["error"]["message"]

    @pytest.mark.asyncio
    async def test_connect_new_missing_password(self, dispatcher, recorder):
        await dispatcher.handle_line(
            _make_request("CONNECT_NEW", {"ssid": "X"}),
        )
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == ERR_MISSING_FIELD

    @pytest.mark.asyncio
    async def test_radio_missing_on(self, dispatcher, recorder):
        await dispatcher.handle_line(_make_request("RADIO", {}))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == ERR_MISSING_FIELD

    @pytest.mark.asyncio
    async def test_switch_profile_missing_id(self, dispatcher, recorder):
        await dispatcher.handle_line(_make_request("SWITCH_PROFILE", {}))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == ERR_MISSING_FIELD

    @pytest.mark.asyncio
    async def test_forget_profile_missing_id(self, dispatcher, recorder):
        await dispatcher.handle_line(_make_request("FORGET_PROFILE", {}))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == ERR_MISSING_FIELD

    @pytest.mark.asyncio
    async def test_reboot_without_confirm(self, dispatcher, recorder, system_mock):
        await dispatcher.handle_line(_make_request("REBOOT", {}))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == ERR_CONFIRMATION_REQUIRED
        system_mock.reboot.assert_not_called()

    @pytest.mark.asyncio
    async def test_shutdown_without_confirm(self, dispatcher, recorder, system_mock):
        await dispatcher.handle_line(_make_request("SHUTDOWN", {}))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == ERR_CONFIRMATION_REQUIRED
        system_mock.shutdown.assert_not_called()

    @pytest.mark.asyncio
    async def test_reboot_with_confirm(self, dispatcher, recorder, system_mock):
        await dispatcher.handle_line(
            _make_request("REBOOT", {"confirm": True}),
        )
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is True
        assert resp["data"]["will_execute_in_seconds"] == 5
        system_mock.reboot.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_shutdown_with_confirm(self, dispatcher, recorder, system_mock):
        await dispatcher.handle_line(
            _make_request("SHUTDOWN", {"confirm": True}),
        )
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is True
        system_mock.shutdown.assert_awaited_once()


# --------------------------------------------------------------------------
# 예외 처리
# --------------------------------------------------------------------------
class TestExceptionHandling:
    @pytest.mark.asyncio
    async def test_wifi_error_propagates_code(
        self, dispatcher, wifi_mock, recorder,
    ):
        wifi_mock.get_status.side_effect = WifiError("WIFI_TIMEOUT", "타임아웃")
        await dispatcher.handle_line(_make_request("STATUS"))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == "WIFI_TIMEOUT"
        assert resp["error"]["message"] == "타임아웃"

    @pytest.mark.asyncio
    async def test_unexpected_exception_to_internal_error(
        self, dispatcher, wifi_mock, recorder,
    ):
        wifi_mock.scan.side_effect = RuntimeError("boom")
        await dispatcher.handle_line(_make_request("SCAN"))
        resp = await _wait_for_response(recorder)
        assert resp["ok"] is False
        assert resp["error"]["code"] == ERR_INTERNAL_ERROR


# --------------------------------------------------------------------------
# 직렬 처리
# --------------------------------------------------------------------------
class TestSerialQueue:
    @pytest.mark.asyncio
    async def test_commands_processed_in_order(
        self, dispatcher, wifi_mock, recorder,
    ):
        order: list[str] = []

        async def slow_status() -> dict:
            await asyncio.sleep(0.05)
            order.append("status")
            return {"connected": False}

        async def fast_list() -> list:
            order.append("list")
            return []

        wifi_mock.get_status.side_effect = slow_status
        wifi_mock.list_profiles.side_effect = fast_list

        # 두 명령을 빠르게 enqueue
        await dispatcher.handle_line(_make_request("STATUS", rid="r1"))
        await dispatcher.handle_line(_make_request("LIST_PROFILES", rid="r2"))

        # 둘 다 응답 올 때까지 대기
        for _ in range(100):
            if len(recorder.lines) >= 2:
                break
            await asyncio.sleep(0.02)

        assert len(recorder.lines) == 2
        responses = recorder.responses()
        assert responses[0]["id"] == "r1"
        assert responses[1]["id"] == "r2"
        # STATUS가 LIST_PROFILES보다 먼저 처리되었어야 함 (FIFO)
        assert order == ["status", "list"]


# --------------------------------------------------------------------------
# 타임아웃
# --------------------------------------------------------------------------
class TestTimeout:
    @pytest.mark.asyncio
    async def test_command_timeout_returns_error(
        self, wifi_mock, system_mock, recorder, monkeypatch,
    ):
        # PING 핸들러가 타임아웃하도록 강제 (PING 타임아웃을 0.1초로 하려면
        # COMMAND_TIMEOUTS 직접 패치)
        from rpi_wifi_control import command_dispatcher as cd_mod
        from rpi_wifi_control import protocol as proto

        # PING이 느려지도록 핸들러 자체 패치 — protocol 시간 패치는 부작용 큼
        # 대신 SCAN 타임아웃을 0.1초로 패치하고 wifi.scan을 1초 sleep으로
        monkeypatch.setitem(proto.COMMAND_TIMEOUTS, "SCAN", 0.1)

        async def slow_scan() -> list:
            await asyncio.sleep(1.0)
            return []

        wifi_mock.scan.side_effect = slow_scan

        d = cd_mod.CommandDispatcher(wifi=wifi_mock, system=system_mock, send=recorder)
        await d.start()
        try:
            await d.handle_line(_make_request("SCAN"))
            resp = await _wait_for_response(recorder, timeout=2.0)
            assert resp["ok"] is False
            assert resp["error"]["code"] == ERR_INTERNAL_ERROR
            assert "타임아웃" in resp["error"]["message"]
        finally:
            await d.stop()
