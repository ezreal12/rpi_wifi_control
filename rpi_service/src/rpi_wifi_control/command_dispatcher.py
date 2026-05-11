"""command_dispatcher.py — 직렬(순차) 명령 큐 + 타임아웃 + 핸들러 dispatch.

design.md §6.6 명세를 따른다:
- handle_line(line): NDJSON 한 줄 수신 → decode → enqueue
- 내부 worker가 큐에서 꺼내 한 번에 한 명령씩 처리
- 명령 종류별 handler dispatch (WifiController / SystemController)
- COMMAND_TIMEOUTS에 정의된 명령별 타임아웃 적용
- 예외 시 자동 에러 응답 (Response(ok=false, error={code, message}))
- REBOOT/SHUTDOWN은 confirm:true 필수, 즉시 응답 후 5초 뒤 실행
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Awaitable, Callable

from .protocol import (
    ALL_COMMANDS,
    CMD_CONNECT_NEW,
    CMD_DISCONNECT,
    CMD_FORGET_PROFILE,
    CMD_LIST_PROFILES,
    CMD_NET_STATUS,
    CMD_PING,
    CMD_RADIO,
    CMD_REBOOT,
    CMD_SCAN,
    CMD_SHUTDOWN,
    CMD_STATUS,
    CMD_SWITCH_PROFILE,
    CMD_SYS_INFO,
    COMMAND_TIMEOUTS,
    ERR_CONFIRMATION_REQUIRED,
    ERR_INTERNAL_ERROR,
    ERR_MISSING_FIELD,
    ERR_UNKNOWN_COMMAND,
    ProtocolDecodeError,
    Request,
    Response,
    decode,
    encode,
    make_response_error,
    make_response_ok,
)
from .system_controller import SystemController
from .wifi_controller import WifiController, WifiError

logger = logging.getLogger(__name__)

SendCallback = Callable[[bytes], Awaitable[None]]

# 명령에 타임아웃 미정의 시 fallback
_DEFAULT_TIMEOUT_SECONDS = 5.0
# REBOOT/SHUTDOWN의 실제 실행 지연 (즉시 응답 후 N초 뒤)
_DELAYED_EXEC_SECONDS = 5


class CommandDispatcher:
    """순차(직렬) 명령 큐 디스패처.

    한 번에 하나의 명령만 처리하여 race condition을 제거한다.
    모든 응답은 send 콜백을 통해 송신되고, 실패 시 자동으로 에러 응답을 반환한다.
    """

    def __init__(
        self,
        wifi: WifiController,
        system: SystemController,
        send: SendCallback,
    ) -> None:
        self._wifi = wifi
        self._system = system
        self._send = send
        self._queue: asyncio.Queue[Request] = asyncio.Queue()
        self._worker: asyncio.Task | None = None
        self._running: bool = False

    # -----------------------------------------------------------------
    # Lifecycle
    # -----------------------------------------------------------------
    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._worker = asyncio.create_task(self._run(), name="command-dispatcher")
        logger.info("CommandDispatcher started")

    async def stop(self) -> None:
        self._running = False
        if self._worker is not None:
            self._worker.cancel()
            try:
                await self._worker
            except asyncio.CancelledError:
                pass
            except Exception:
                logger.exception("dispatcher worker raised on stop")
            self._worker = None
        logger.info("CommandDispatcher stopped")

    async def reset(self) -> None:
        """연결 해제 시 호출: 진행 중인 명령 취소 + 큐 비우기 + 워커 재시작."""
        if not self._running:
            return
        if self._worker is not None and not self._worker.done():
            self._worker.cancel()
            try:
                await self._worker
            except (asyncio.CancelledError, Exception):
                pass
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                break
        self._worker = asyncio.create_task(self._run(), name="command-dispatcher")
        logger.info("CommandDispatcher reset (queue cleared, worker restarted)")


    # -----------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------
    async def handle_line(self, line: bytes) -> None:
        """SppServer가 수신한 한 줄을 받아 디코드 + 큐에 enqueue."""
        try:
            msg = decode(line)
        except ProtocolDecodeError as e:
            # id를 알 수 없으므로 응답 불가 — 로그만 남김
            preview = line[:120].decode("utf-8", errors="replace")
            logger.warning("invalid message (decode failed): %s | line=%r", e, preview)
            return

        if not isinstance(msg, Request):
            logger.warning(
                "expected Request, got %s — ignored", type(msg).__name__,
            )
            return

        if msg.cmd not in ALL_COMMANDS:
            await self._send_response(
                make_response_error(
                    msg.id, ERR_UNKNOWN_COMMAND, f"알 수 없는 명령: {msg.cmd}",
                ),
            )
            return

        await self._queue.put(msg)

    # -----------------------------------------------------------------
    # Worker loop
    # -----------------------------------------------------------------
    async def _run(self) -> None:
        while self._running:
            try:
                req = await self._queue.get()
            except asyncio.CancelledError:
                break
            try:
                await self._dispatch(req)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.exception("dispatch unhandled error: %s", e)
                await self._send_response(
                    make_response_error(req.id, ERR_INTERNAL_ERROR, str(e)),
                )

    async def _dispatch(self, req: Request) -> None:
        """단일 명령 처리: 타임아웃 + 예외 → 자동 에러 응답."""
        timeout = COMMAND_TIMEOUTS.get(req.cmd, _DEFAULT_TIMEOUT_SECONDS)
        logger.info("dispatch: cmd=%s id=%s timeout=%.1fs", req.cmd, req.id, timeout)
        try:
            response = await asyncio.wait_for(
                self._handle_command(req), timeout=timeout,
            )
        except asyncio.TimeoutError:
            logger.warning("command timeout: cmd=%s id=%s", req.cmd, req.id)
            response = make_response_error(
                req.id, ERR_INTERNAL_ERROR, f"명령 타임아웃: {req.cmd}",
            )
        except WifiError as e:
            logger.warning(
                "WifiError: cmd=%s id=%s code=%s msg=%s",
                req.cmd, req.id, e.code, e.message,
            )
            response = make_response_error(req.id, e.code, e.message)
        except Exception as e:
            logger.exception("command failed: cmd=%s id=%s", req.cmd, req.id)
            response = make_response_error(req.id, ERR_INTERNAL_ERROR, str(e))
        await self._send_response(response)

    # -----------------------------------------------------------------
    # Command handlers
    # -----------------------------------------------------------------
    async def _handle_command(self, req: Request) -> Response:
        cmd = req.cmd
        data = req.data or {}

        if cmd == CMD_PING:
            return make_response_ok(req.id, {
                "pong": True,
                "server_time": datetime.now(timezone.utc).isoformat(),
            })

        if cmd == CMD_STATUS:
            result = await self._wifi.get_status()
            return make_response_ok(req.id, result)

        if cmd == CMD_SCAN:
            networks = await self._wifi.scan()
            return make_response_ok(req.id, {"networks": networks})

        if cmd == CMD_CONNECT_NEW:
            missing = self._missing_field(data, "ssid")
            if missing is not None:
                return missing(req.id)
            missing = self._missing_field(data, "password")
            if missing is not None:
                return missing(req.id)
            result = await self._wifi.connect_new(
                str(data["ssid"]),
                str(data["password"]),
                bool(data.get("hidden", False)),
            )
            return make_response_ok(req.id, result)

        if cmd == CMD_LIST_PROFILES:
            profiles = await self._wifi.list_profiles()
            return make_response_ok(req.id, {"profiles": profiles})

        if cmd == CMD_SWITCH_PROFILE:
            missing = self._missing_field(data, "profile_id")
            if missing is not None:
                return missing(req.id)
            result = await self._wifi.switch_profile(str(data["profile_id"]))
            return make_response_ok(req.id, result)

        if cmd == CMD_FORGET_PROFILE:
            missing = self._missing_field(data, "profile_id")
            if missing is not None:
                return missing(req.id)
            await self._wifi.forget_profile(str(data["profile_id"]))
            return make_response_ok(req.id, {"deleted": str(data["profile_id"])})

        if cmd == CMD_DISCONNECT:
            await self._wifi.disconnect()
            return make_response_ok(req.id, {})

        if cmd == CMD_RADIO:
            if "on" not in data:
                return make_response_error(
                    req.id, ERR_MISSING_FIELD, "on",
                )
            actual = await self._wifi.set_radio(bool(data["on"]))
            return make_response_ok(req.id, {"on": bool(actual)})

        if cmd == CMD_SYS_INFO:
            info = await self._system.get_sys_info()
            return make_response_ok(req.id, info)

        if cmd == CMD_NET_STATUS:
            status = await self._system.get_net_status()
            return make_response_ok(req.id, status)

        if cmd == CMD_REBOOT:
            if not bool(data.get("confirm")):
                return make_response_error(
                    req.id,
                    ERR_CONFIRMATION_REQUIRED,
                    "재부팅은 data.confirm=true 가 필요합니다",
                )
            await self._system.reboot(delay_seconds=_DELAYED_EXEC_SECONDS)
            return make_response_ok(
                req.id, {"will_execute_in_seconds": _DELAYED_EXEC_SECONDS},
            )

        if cmd == CMD_SHUTDOWN:
            if not bool(data.get("confirm")):
                return make_response_error(
                    req.id,
                    ERR_CONFIRMATION_REQUIRED,
                    "종료는 data.confirm=true 가 필요합니다",
                )
            await self._system.shutdown(delay_seconds=_DELAYED_EXEC_SECONDS)
            return make_response_ok(
                req.id, {"will_execute_in_seconds": _DELAYED_EXEC_SECONDS},
            )

        # ALL_COMMANDS 통과했지만 핸들러 누락 (방어적)
        return make_response_error(req.id, ERR_UNKNOWN_COMMAND, cmd)

    # -----------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------
    @staticmethod
    def _missing_field(
        data: dict, field: str,
    ) -> Callable[[str], Response] | None:
        """필수 필드 누락 시 에러 응답 생성 클로저 반환, 없으면 None."""
        if field not in data:
            def _make(rid: str) -> Response:
                return make_response_error(rid, ERR_MISSING_FIELD, field)
            return _make
        return None

    async def _send_response(self, response: Response) -> None:
        try:
            await self._send(encode(response))
        except Exception as e:
            logger.warning(
                "send response failed (id=%s, ok=%s): %s",
                response.id, response.ok, e,
            )
