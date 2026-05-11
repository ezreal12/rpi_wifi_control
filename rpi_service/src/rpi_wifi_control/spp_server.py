"""spp_server.py — BlueZ D-Bus Profile API 기반 SPP/RFCOMM 서버.

design.md §6.5 명세를 따른다:
- BlueZ ProfileManager1.RegisterProfile()로 SPP UUID 등록
- Profile1.NewConnection()에서 file descriptor 수신 → asyncio Stream으로 변환
- 단일 클라이언트 정책 (두 번째 연결은 즉시 reject)
- on_message / on_connect / on_disconnect 콜백 호출
- send(line)으로 현재 연결된 클라이언트에 송신, 미연결 시 silently drop

GLib MainLoop은 별도 daemon 스레드에서 실행하여 D-Bus 시그널/메서드를 dispatch.
NewConnection은 GLib 스레드에서 호출되므로 asyncio.run_coroutine_threadsafe로 루프에 전달.
"""
from __future__ import annotations

import asyncio
import logging
import os
import socket as _socket
import threading
from typing import Any, Awaitable, Callable

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 상수
# ---------------------------------------------------------------------------
SPP_UUID = "00001101-0000-1000-8000-00805F9B34FB"
PROFILE_PATH = "/org/bluez/serial_port_profile"
ADAPTER_PATH = "/org/bluez/hci0"

ProfileManager_IFACE = "org.bluez.ProfileManager1"
Profile1_IFACE = "org.bluez.Profile1"
Adapter1_IFACE = "org.bluez.Adapter1"
Properties_IFACE = "org.freedesktop.DBus.Properties"

OnMessageCallback = Callable[[bytes], Awaitable[None]]
OnConnectCallback = Callable[[], Awaitable[None]]
OnDisconnectCallback = Callable[[], Awaitable[None]]


# ---------------------------------------------------------------------------
# Profile1 D-Bus 객체
# ---------------------------------------------------------------------------
class _SppProfile(dbus.service.Object):
    """BlueZ Profile1 인터페이스를 구현한 D-Bus 객체.

    NewConnection 콜백에서 fd(file descriptor)를 받아 상위 핸들러로 전달.
    GLib MainLoop 스레드에서 호출됨 — asyncio 루프와의 격리에 유의.
    """

    def __init__(
        self,
        bus: dbus.SystemBus,
        on_new_connection: Callable[[str, int, dict[str, Any]], None],
    ) -> None:
        super().__init__(bus, PROFILE_PATH)
        self._on_new_connection = on_new_connection

    @dbus.service.method(Profile1_IFACE, in_signature="oha{sv}", out_signature="")
    def NewConnection(self, path, fd, properties):  # noqa: N802 (D-Bus 이름)
        """클라이언트 연결 시 BlueZ가 호출. fd 소유권이 우리에게 이전된다."""
        try:
            # dbus.types.UnixFd → int
            if hasattr(fd, "take"):
                fd_int = fd.take()
            else:
                fd_int = int(fd)
            props = dict(properties) if properties else {}
            logger.info("BlueZ NewConnection: device=%s fd=%d", path, fd_int)
            self._on_new_connection(str(path), fd_int, props)
        except Exception:
            logger.exception("NewConnection handler raised")

    @dbus.service.method(Profile1_IFACE, in_signature="o", out_signature="")
    def RequestDisconnection(self, path):  # noqa: N802
        """BlueZ가 연결 해제를 요청 — 로그만 남김 (실제 정리는 read 루프에서)."""
        logger.info("BlueZ RequestDisconnection: %s", path)

    @dbus.service.method(Profile1_IFACE, in_signature="", out_signature="")
    def Release(self):  # noqa: N802
        """프로필이 해제됨 (UnregisterProfile 시)."""
        logger.info("BlueZ Profile released")


# ---------------------------------------------------------------------------
# SppServer
# ---------------------------------------------------------------------------
class SppServer:
    """BlueZ D-Bus Profile API + RFCOMM 소켓을 단일 클라이언트로 노출.

    - start(): D-Bus 등록 + Adapter 설정 + GLib MainLoop 백그라운드 시작
    - stop(): UnregisterProfile + 연결 정리 + GLib MainLoop 종료
    - send(line): 현재 연결된 클라이언트에 송신 (미연결 시 무시)
    - is_connected: 연결 여부

    NewConnection 콜백은 GLib 스레드에서 호출되며,
    asyncio.run_coroutine_threadsafe로 메인 루프에 dispatch한다.
    """

    def __init__(
        self,
        on_message: OnMessageCallback,
        on_connect: OnConnectCallback,
        on_disconnect: OnDisconnectCallback,
        alias: str = "RPi-WiFi-Control",
    ) -> None:
        self._on_message = on_message
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect
        self._alias = alias

        self._loop: asyncio.AbstractEventLoop | None = None
        self._bus: dbus.SystemBus | None = None
        self._profile: _SppProfile | None = None
        self._profile_manager: dbus.Interface | None = None

        # GLib MainLoop (daemon thread)
        self._glib_loop: GLib.MainLoop | None = None
        self._glib_thread: threading.Thread | None = None

        # 연결 상태
        self._writer: asyncio.StreamWriter | None = None
        self._reader_task: asyncio.Task | None = None
        self._connected: bool = False
        self._lock = asyncio.Lock()

    # -----------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------
    async def start(self) -> None:
        """D-Bus Profile 등록 + Adapter 설정 + GLib MainLoop 시작."""
        self._loop = asyncio.get_running_loop()

        # GLib + dbus-python 초기화 (set_as_default는 idempotent)
        DBusGMainLoop(set_as_default=True)
        self._bus = dbus.SystemBus()

        # Profile 등록
        self._profile = _SppProfile(self._bus, self._handle_new_connection_thread_safe)
        self._profile_manager = dbus.Interface(
            self._bus.get_object("org.bluez", "/org/bluez"),
            ProfileManager_IFACE,
        )

        opts: dict[str, Any] = {
            "Name": "RPi WiFi Control",
            "Role": "server",
            "RequireAuthentication": dbus.Boolean(False),
            "RequireAuthorization": dbus.Boolean(False),
            "AutoConnect": dbus.Boolean(False),
            "Channel": dbus.UInt16(22),
        }
        try:
            self._profile_manager.RegisterProfile(PROFILE_PATH, SPP_UUID, opts)
            logger.info("RegisterProfile OK: path=%s uuid=%s", PROFILE_PATH, SPP_UUID)
        except dbus.DBusException as e:
            logger.exception("RegisterProfile failed: %s", e)
            raise

        # Adapter 설정 (alias, discoverable, pairable)
        try:
            self._configure_adapter()
        except dbus.DBusException as e:
            # adapter 설정 실패는 fatal 아님 (이미 powered 등)
            logger.warning("adapter configuration partial failure: %s", e)

        # GLib MainLoop 백그라운드 스레드 시작
        self._start_glib_loop()

        logger.info("SPP server started (alias=%s, channel=22)", self._alias)

    async def stop(self) -> None:
        """프로필 해제 + 연결 정리 + GLib MainLoop 종료."""
        logger.info("SPP server stopping...")

        # 활성 연결 닫기
        await self._close_connection()

        # UnregisterProfile
        if self._profile_manager is not None:
            try:
                self._profile_manager.UnregisterProfile(PROFILE_PATH)
                logger.info("UnregisterProfile OK")
            except dbus.DBusException as e:
                logger.warning("UnregisterProfile failed: %s", e)

        # GLib MainLoop 종료
        if self._glib_loop is not None and self._glib_loop.is_running():
            self._glib_loop.quit()
        if self._glib_thread is not None:
            self._glib_thread.join(timeout=2.0)

        # Profile object 해제
        if self._profile is not None:
            try:
                self._profile.remove_from_connection()
            except Exception:
                logger.debug("remove_from_connection failed", exc_info=True)

        self._profile = None
        self._profile_manager = None
        self._bus = None
        self._glib_loop = None
        self._glib_thread = None
        logger.info("SPP server stopped")

    async def send(self, line: bytes) -> None:
        """현재 연결된 클라이언트에 한 줄 송신. 미연결 시 silently drop."""
        if not self._connected or self._writer is None:
            logger.debug("send dropped: not connected")
            return
        try:
            self._writer.write(line)
            await self._writer.drain()
        except (ConnectionError, OSError, asyncio.CancelledError) as e:
            logger.warning("send failed: %s", e)
            # 끊긴 경우 정리 (write loop가 다음 read에서 EOF로 처리할 것)
            await self._close_connection()
        except Exception as e:
            logger.exception("unexpected send error: %s", e)

    @property
    def is_connected(self) -> bool:
        return self._connected

    # -----------------------------------------------------------------
    # 내부: D-Bus / Adapter / GLib
    # -----------------------------------------------------------------
    def _configure_adapter(self) -> None:
        """Adapter1 속성 설정: Powered, Alias, Discoverable, Pairable."""
        assert self._bus is not None
        adapter_props = dbus.Interface(
            self._bus.get_object("org.bluez", ADAPTER_PATH),
            Properties_IFACE,
        )

        def _set(key: str, value: Any) -> None:
            try:
                adapter_props.Set(Adapter1_IFACE, key, value)
                logger.debug("adapter set %s=%s", key, value)
            except dbus.DBusException as e:
                logger.warning("adapter set %s=%s failed: %s", key, value, e)

        _set("Powered", dbus.Boolean(True))
        _set("Alias", dbus.String(self._alias))
        _set("DiscoverableTimeout", dbus.UInt32(0))
        _set("PairableTimeout", dbus.UInt32(0))
        _set("Discoverable", dbus.Boolean(True))
        _set("Pairable", dbus.Boolean(True))

    def _start_glib_loop(self) -> None:
        """GLib MainLoop을 daemon 스레드에서 실행."""
        self._glib_loop = GLib.MainLoop()

        def _run() -> None:
            try:
                logger.debug("GLib MainLoop starting")
                self._glib_loop.run()  # type: ignore[union-attr]
                logger.debug("GLib MainLoop exited")
            except Exception:
                logger.exception("GLib MainLoop crashed")

        self._glib_thread = threading.Thread(
            target=_run, name="bluez-glib-mainloop", daemon=True,
        )
        self._glib_thread.start()

    # -----------------------------------------------------------------
    # 내부: NewConnection 처리
    # -----------------------------------------------------------------
    def _handle_new_connection_thread_safe(
        self, path: str, fd: int, props: dict[str, Any]
    ) -> None:
        """GLib 스레드에서 호출됨 — 단일 클라이언트 정책 + asyncio dispatch."""
        if self._connected:
            # 두 번째 연결 거부 — fd 즉시 close
            logger.warning(
                "second connection rejected (already connected): path=%s", path,
            )
            try:
                os.close(fd)
            except OSError:
                logger.debug("os.close on rejected fd failed", exc_info=True)
            return

        if self._loop is None:
            logger.error("asyncio loop not initialized — closing fd")
            try:
                os.close(fd)
            except OSError:
                pass
            return

        # asyncio 루프로 전달
        try:
            asyncio.run_coroutine_threadsafe(
                self._handle_new_connection(path, fd), self._loop,
            )
        except Exception:
            logger.exception("run_coroutine_threadsafe failed — closing fd")
            try:
                os.close(fd)
            except OSError:
                pass

    async def _handle_new_connection(self, path: str, fd: int) -> None:
        """fd → socket → asyncio StreamReader/Writer 변환 + read 루프 시작."""
        async with self._lock:
            if self._connected:
                # race: 이미 다른 연결이 잡혔다면 이 fd는 닫고 종료
                logger.warning("race: already connected, closing duplicate fd=%d", fd)
                try:
                    os.close(fd)
                except OSError:
                    pass
                return

            sock: _socket.socket | None = None
            try:
                # fd 소유권 이전: socket 객체가 fd를 관리 (close 시 fd도 close)
                sock = _socket.socket(fileno=fd)
                sock.setblocking(False)
                reader, writer = await asyncio.open_connection(sock=sock)
                # asyncio.open_connection이 sock 소유권을 가져감
                sock = None

                self._writer = writer
                self._connected = True

                logger.info("client connected: device=%s", path)
            except Exception:
                logger.exception("failed to wrap fd as asyncio stream")
                # sock이 살아있다면 close
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass
                else:
                    # sock 소유권을 open_connection이 가져갔지만 실패한 경우
                    # fd는 이미 OS에서 닫혔거나 누수 가능 — 보수적으로 시도
                    try:
                        os.close(fd)
                    except OSError:
                        pass
                self._writer = None
                self._connected = False
                return

        # on_connect 콜백 (락 밖)
        try:
            await self._on_connect()
        except Exception:
            logger.exception("on_connect callback raised")

        # read 루프
        self._reader_task = asyncio.create_task(
            self._read_loop(reader, writer), name="spp-read-loop",
        )

    async def _read_loop(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
    ) -> None:
        """클라이언트로부터 NDJSON 한 줄씩 읽어 on_message 호출. EOF/예외 시 종료."""
        try:
            while True:
                try:
                    line = await reader.readline()
                except (ConnectionError, OSError) as e:
                    logger.info("read loop connection error: %s", e)
                    break
                if not line:
                    logger.info("read loop EOF: client disconnected")
                    break
                try:
                    await self._on_message(line)
                except Exception:
                    logger.exception("on_message handler raised")
        except asyncio.CancelledError:
            logger.debug("read loop cancelled")
            raise
        finally:
            await self._close_connection()

    async def _close_connection(self) -> None:
        """현재 연결을 정리하고 on_disconnect 호출."""
        async with self._lock:
            if not self._connected and self._writer is None:
                return
            was_connected = self._connected
            writer = self._writer
            self._writer = None
            self._connected = False

        # writer 닫기 (락 밖)
        if writer is not None:
            try:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), timeout=2.0)
                except asyncio.TimeoutError:
                    logger.debug("writer.wait_closed timeout")
            except Exception:
                logger.debug("writer close failed", exc_info=True)

        if was_connected:
            try:
                await self._on_disconnect()
            except Exception:
                logger.exception("on_disconnect callback raised")
            logger.info("client disconnected")

        # 읽기 task 정리 (자기 자신을 cancel하면 안 됨)
        task = self._reader_task
        if task is not None and task is not asyncio.current_task():
            self._reader_task = None
            if not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
