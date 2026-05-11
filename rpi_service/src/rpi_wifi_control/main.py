"""main.py — 엔트리포인트, 컴포넌트 조립, graceful shutdown.

design.md §6.8 명세를 따른다:
- Config 로드, 로깅 설정
- WifiController / SystemController / NetworkMonitor / SppServer /
  EventBroadcaster / CommandDispatcher 인스턴스화
- SppServer 콜백을 dispatcher.handle_line으로 연결
- NetworkMonitor의 on_event를 broadcaster.emit으로 연결
- SIGINT/SIGTERM 수신 시 graceful shutdown
"""
from __future__ import annotations

import asyncio
import logging
import signal

from .command_dispatcher import CommandDispatcher
from .config import load_config
from .event_broadcaster import EventBroadcaster
from .logging_config import setup_logging
from .network_monitor import NetworkMonitor
from .pairing_agent import PairingAgent
from .spp_server import SppServer
from .system_controller import SystemController
from .wifi_controller import WifiController

logger = logging.getLogger(__name__)


async def amain() -> None:
    """비동기 메인 루프: 컴포넌트 시작 → 시그널 대기 → graceful shutdown."""
    # 1) 설정 + 로깅
    config = load_config()
    setup_logging(getattr(config, "log_level", "INFO"))
    logger.info(
        "rpi-wifi-control starting (version=%s)",
        getattr(config, "service_version", "0.1.0"),
    )

    # 2) Controller 인스턴스
    wifi = WifiController(iface=getattr(config, "wifi_interface", "wlan0"))
    system = SystemController(
        service_version=getattr(config, "service_version", "0.1.0"),
    )

    # 3) SppServer는 send 콜백이 broadcaster/dispatcher에 필요하므로 전방 선언
    spp_server: SppServer | None = None

    async def safe_send(line: bytes) -> None:
        """현재 연결된 클라이언트에 송신. 미연결 시 silently drop."""
        if spp_server is not None and spp_server.is_connected:
            await spp_server.send(line)

    # 4) Broadcaster + Monitor + Dispatcher
    broadcaster = EventBroadcaster(send=safe_send)
    monitor = NetworkMonitor(
        on_event=broadcaster.emit,
        wifi_iface=getattr(config, "wifi_interface", "wlan0"),
    )
    dispatcher = CommandDispatcher(wifi=wifi, system=system, send=safe_send)

    # 5) SppServer 콜백
    async def on_message(line: bytes) -> None:
        await dispatcher.handle_line(line)

    async def on_connect() -> None:
        logger.info("client connected (notify dispatcher/monitor if needed)")

    async def on_disconnect() -> None:
        logger.info("client disconnected")
        await dispatcher.reset()

    spp_server = SppServer(
        on_message=on_message,
        on_connect=on_connect,
        on_disconnect=on_disconnect,
        alias=getattr(config, "bt_alias", "RPi-WiFi-Control"),
    )

    # 5-1) PairingAgent — Just-Works 페어링 + 자동 Trust 처리.
    # SPP 프로필이 시작되기 전에 Agent가 등록되어 있어야 BlueZ가 inbound
    # 페어링/인증 요청을 우리에게 라우팅한다.
    pairing_agent = PairingAgent()

    # 6) graceful shutdown signal handlers
    stop_event = asyncio.Event()

    def _signal_stop() -> None:
        logger.info("signal received — initiating shutdown")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _signal_stop)
        except (NotImplementedError, RuntimeError):
            # Windows 또는 sub-thread 등에서는 무시
            logger.debug("add_signal_handler not supported for %s", sig)

    # 7) 컴포넌트 시작 → 메인 wait → shutdown
    try:
        await dispatcher.start()
        try:
            await monitor.start()
        except Exception:
            logger.exception("network_monitor start failed (continuing)")
        # PairingAgent는 spp_server 보다 먼저 등록 (inbound 페어링 대비).
        # 등록 실패는 fatal 아님 — 사용자가 수동으로 bt-agent를 띄운 경우 등.
        try:
            pairing_agent.start()
            logger.info("PairingAgent started")
        except Exception:
            logger.warning(
                "PairingAgent start failed — continuing without in-process agent",
                exc_info=True,
            )
        try:
            await spp_server.start()
        except Exception:
            logger.exception("spp_server start failed — shutting down")
            stop_event.set()

        logger.info("rpi-wifi-control ready")
        await stop_event.wait()
    finally:
        logger.info("shutting down...")
        # 역순 종료
        try:
            await spp_server.stop()
        except Exception:
            logger.exception("spp_server stop failed")
        try:
            pairing_agent.stop()
            logger.info("PairingAgent stopped")
        except Exception:
            logger.exception("pairing_agent stop failed")
        try:
            await monitor.stop()
        except Exception:
            logger.exception("monitor stop failed")
        try:
            await dispatcher.stop()
        except Exception:
            logger.exception("dispatcher stop failed")
        logger.info("shutdown complete")


def main() -> None:
    """동기 엔트리포인트 — `python -m rpi_wifi_control` 진입점."""
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        # asyncio.run이 CancelledError 처리 후 KeyboardInterrupt 재발생 가능
        pass


if __name__ == "__main__":
    main()
