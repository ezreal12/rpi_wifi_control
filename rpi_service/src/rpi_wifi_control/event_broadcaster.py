"""event_broadcaster.py — 서버 자발적 이벤트 송신.

design.md §6.7 명세를 따른다:
- emit(event_name, data)로 Event 메시지 생성 → encode → send
- send 콜백은 미연결 시 silently drop (SppServer.send 책임)
- 송신 실패는 로그만 남기고 swallow (메인 서비스가 죽으면 안 됨)
"""
from __future__ import annotations

import logging
from typing import Awaitable, Callable

from .protocol import ALL_EVENTS, Event, encode

logger = logging.getLogger(__name__)

SendCallback = Callable[[bytes], Awaitable[None]]


class EventBroadcaster:
    """이벤트(서버 → 클라이언트) 송신 헬퍼.

    NetworkMonitor 등이 이 객체의 emit()을 호출하여 이벤트를 broadcast.
    SppServer.send를 콜백으로 받으므로 미연결 시 자동으로 drop된다.
    """

    def __init__(self, send: SendCallback) -> None:
        self._send = send

    async def emit(self, event_name: str, data: dict | None = None) -> None:
        """Event(cmd=event_name, data=data) → encode → send."""
        if event_name not in ALL_EVENTS:
            # 알 수 없는 이벤트 이름이라도 송신은 진행 (계약 위반 로그만)
            logger.warning(
                "emit unknown event: %s — proceeding anyway", event_name,
            )
        payload = data or {}
        event = Event(cmd=event_name, data=payload)
        try:
            await self._send(encode(event))
        except Exception as e:
            logger.warning("emit %s failed: %s", event_name, e)
