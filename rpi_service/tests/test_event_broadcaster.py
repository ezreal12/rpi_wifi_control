"""event_broadcaster.py 단위 테스트.

테스트 범위:
- emit() → Event NDJSON 송신
- 알 수 없는 이벤트 이름도 송신은 진행 (경고 로그만)
- send 콜백 예외 → swallow (서비스 죽으면 안 됨)
- data=None → 빈 dict로 송신
"""
from __future__ import annotations

import json

import pytest

from rpi_wifi_control.event_broadcaster import EventBroadcaster
from rpi_wifi_control.protocol import (
    EVT_BYE,
    EVT_WIFI_CONNECTED,
    EVT_WIFI_CONNECTING,
)


class _Recorder:
    def __init__(self) -> None:
        self.lines: list[bytes] = []

    async def __call__(self, line: bytes) -> None:
        self.lines.append(line)


class _FailingSend:
    async def __call__(self, line: bytes) -> None:
        raise OSError("simulated send failure")


@pytest.mark.asyncio
async def test_emit_known_event() -> None:
    rec = _Recorder()
    eb = EventBroadcaster(send=rec)
    await eb.emit(EVT_WIFI_CONNECTED, {"ssid": "Home", "ip": "1.2.3.4"})
    assert len(rec.lines) == 1
    msg = json.loads(rec.lines[0].decode("utf-8"))
    assert msg["type"] == "event"
    assert msg["cmd"] == "WIFI_CONNECTED"
    assert msg["data"] == {"ssid": "Home", "ip": "1.2.3.4"}


@pytest.mark.asyncio
async def test_emit_event_no_data() -> None:
    rec = _Recorder()
    eb = EventBroadcaster(send=rec)
    await eb.emit(EVT_BYE)
    assert len(rec.lines) == 1
    msg = json.loads(rec.lines[0].decode("utf-8"))
    assert msg["type"] == "event"
    assert msg["cmd"] == "BYE"
    # data 필드는 빈 dict 또는 미포함
    assert msg.get("data", {}) == {}


@pytest.mark.asyncio
async def test_emit_unknown_event_still_sends() -> None:
    rec = _Recorder()
    eb = EventBroadcaster(send=rec)
    await eb.emit("CUSTOM_UNKNOWN_EVT", {"x": 1})
    assert len(rec.lines) == 1
    msg = json.loads(rec.lines[0].decode("utf-8"))
    assert msg["cmd"] == "CUSTOM_UNKNOWN_EVT"


@pytest.mark.asyncio
async def test_emit_swallows_send_exception() -> None:
    eb = EventBroadcaster(send=_FailingSend())
    # 예외가 raise 되지 않아야 함
    await eb.emit(EVT_WIFI_CONNECTING, {"ssid": "Home"})


@pytest.mark.asyncio
async def test_emit_appends_newline() -> None:
    rec = _Recorder()
    eb = EventBroadcaster(send=rec)
    await eb.emit(EVT_WIFI_CONNECTING, {"ssid": "X"})
    assert rec.lines[0].endswith(b"\n")
