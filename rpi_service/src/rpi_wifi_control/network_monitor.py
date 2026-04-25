"""NetworkManager D-Bus 시그널 구독자.

design.md §6.4 의 ``NetworkMonitor`` 인터페이스 구현.

작동 원리
=========

GLib MainLoop 은 별도 ``daemon`` 스레드에서 돌리고, dbus-python 시그널 핸들러는
GLib 스레드 컨텍스트에서 호출된다. 이벤트 콜백 (``on_event``) 은 asyncio
코루틴이므로 ``asyncio.run_coroutine_threadsafe`` 로 메인 이벤트 루프에 투입한다.

상태 매핑 (NM_DEVICE_STATE)
==========================

* 100 = ACTIVATED   → ``WIFI_CONNECTED`` (또는 직전 상태가 disconnected 였으면 RECONNECTED)
*  30 = DISCONNECTED → ``WIFI_DISCONNECTED``
* 그 외 (10, 20, 40, 50, 60, 70, 80, 90, 110, 120) 는 무시.

테스트 가능성
=============

dbus-python / pygobject 는 시스템 패키지로만 제공되며 venv 내에서 import 가
실패할 수 있다. 따라서 import 는 :meth:`NetworkMonitor.start` 에서 lazy 로
수행하며, import 실패 시 ``WARNING`` 로그만 남기고 모니터 동작은 비활성된다
(서비스 자체는 계속 동작).

단위 테스트는 import 가능성 + 메서드 시그니처만 검증한다.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Awaitable, Callable, Sequence

logger = logging.getLogger(__name__)

EventCallback = Callable[[str, dict], Awaitable[None]]


# NM_DEVICE_STATE 상수 (NetworkManager.h)
NM_STATE_DISCONNECTED = 30
NM_STATE_ACTIVATED = 100

# WiFi device type (NM_DEVICE_TYPE_WIFI)
NM_DEVICE_TYPE_WIFI = 2


class NetworkMonitor:
    """NetworkManager D-Bus 시그널 구독.

    Args:
        on_event: ``async def on_event(name: str, data: dict)`` 형태 콜백.
            name ∈ {"WIFI_CONNECTED", "WIFI_DISCONNECTED",
                    "WIFI_RECONNECTED", "SIGNAL_CHANGED"}.
        wifi_iface: 모니터할 인터페이스 (기본 ``wlan0``).
    """

    def __init__(self, on_event: EventCallback, wifi_iface: str = "wlan0"):
        self.on_event = on_event
        self.wifi_iface = wifi_iface
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._stop_event: threading.Event = threading.Event()
        self._glib_mainloop = None  # GLib.MainLoop instance, type kept Any
        self._last_state: int | None = None
        self._enabled: bool = False  # dbus/gi import 성공 여부

    # ------------------------------------------------------------------
    # public lifecycle
    # ------------------------------------------------------------------
    async def start(self) -> None:
        """모니터 스레드 시작. dbus/gi import 실패 시 비활성으로 유지."""
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            logger.error("NetworkMonitor.start: no running asyncio loop")
            return

        # lazy import: dbus / gi 가 없을 수도 있다 (venv 내).
        try:
            self._init_dbus_imports()
        except ImportError as e:
            logger.warning(
                "NetworkMonitor disabled: dbus/gi import failed (%s). "
                "Status events will not be emitted via D-Bus.",
                e,
            )
            self._enabled = False
            return

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_thread,
            name="NetworkMonitor-GLib",
            daemon=True,
        )
        self._thread.start()
        self._enabled = True
        logger.info("NetworkMonitor started (iface=%s)", self.wifi_iface)

    async def stop(self) -> None:
        """GLib MainLoop quit + thread join."""
        self._stop_event.set()
        if self._glib_mainloop is not None:
            try:
                # GLib.MainLoop.quit 은 thread-safe.
                self._glib_mainloop.quit()
            except Exception:  # pragma: no cover - 방어적
                logger.exception("error quitting GLib MainLoop")
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            if self._thread.is_alive():  # pragma: no cover
                logger.warning("NetworkMonitor thread did not stop in time")
        self._enabled = False
        logger.info("NetworkMonitor stopped")

    # ------------------------------------------------------------------
    # internals
    # ------------------------------------------------------------------
    def _init_dbus_imports(self) -> None:
        """import dbus / gi.repository.GLib. 실패 시 ImportError raise."""
        # 별도 import 로 분리하여 어느 라이브러리 문제인지 명확히.
        import dbus  # noqa: F401  (pyright/import 검증용)
        from dbus.mainloop.glib import DBusGMainLoop  # noqa: F401
        from gi.repository import GLib  # noqa: F401

    def _run_thread(self) -> None:  # pragma: no cover - dbus 환경 필요
        """GLib MainLoop 스레드 본체. 시그널 등록 + 루프 시작."""
        try:
            import dbus
            from dbus.mainloop.glib import DBusGMainLoop
            from gi.repository import GLib
        except ImportError:
            logger.exception("NetworkMonitor thread: lazy import failed")
            return

        try:
            DBusGMainLoop(set_as_default=True)
            bus = dbus.SystemBus()
        except Exception:
            logger.exception("NetworkMonitor: failed to attach to system D-Bus")
            return

        # NM Device.StateChanged 시그널 구독
        # signal: (UInt32 new_state, UInt32 old_state, UInt32 reason)
        try:
            bus.add_signal_receiver(
                self._on_state_changed,
                signal_name="StateChanged",
                dbus_interface="org.freedesktop.NetworkManager.Device",
                bus_name="org.freedesktop.NetworkManager",
                path_keyword="path",
            )
        except Exception:
            logger.exception("NetworkMonitor: add_signal_receiver failed")
            return

        self._glib_mainloop = GLib.MainLoop()
        try:
            self._glib_mainloop.run()
        except Exception:
            logger.exception("NetworkMonitor: GLib MainLoop crashed")
        finally:
            logger.debug("NetworkMonitor: MainLoop exited")

    def _on_state_changed(  # pragma: no cover - dbus 환경 필요
        self,
        new_state,
        old_state,
        reason,
        path=None,
    ) -> None:
        """D-Bus 시그널 핸들러 (GLib 스레드 컨텍스트)."""
        try:
            new_state_i = int(new_state)
        except (TypeError, ValueError):
            return

        # 인터페이스 필터: path 가 wlan0 디바이스의 경로인지 확인.
        if path is not None and not self._path_is_wifi_iface(str(path)):
            return

        event_name: str | None = None
        data: dict = {}

        if new_state_i == NM_STATE_ACTIVATED:
            if self._last_state == NM_STATE_DISCONNECTED:
                event_name = "WIFI_RECONNECTED"
            else:
                event_name = "WIFI_CONNECTED"
            data = {"ssid": self._current_ssid_or_none()}
        elif new_state_i == NM_STATE_DISCONNECTED:
            event_name = "WIFI_DISCONNECTED"
            try:
                data = {"reason": int(reason)}
            except (TypeError, ValueError):
                data = {}

        self._last_state = new_state_i

        if event_name is None:
            return

        self._dispatch(event_name, data)

    def _path_is_wifi_iface(self, path: str) -> bool:  # pragma: no cover
        """object path 가 self.wifi_iface 의 디바이스인지 확인.

        간단히 NM 의 object path 는 ``/org/freedesktop/NetworkManager/Devices/N``
        형태라 path 만으로는 인터페이스 명을 알 수 없다. 따라서 D-Bus 로
        디바이스의 ``Interface`` 속성을 조회한다. 실패 시 True 로 fallback
        (필터링 무시).
        """
        try:
            import dbus
            bus = dbus.SystemBus()
            obj = bus.get_object("org.freedesktop.NetworkManager", path)
            props = dbus.Interface(obj, "org.freedesktop.DBus.Properties")
            iface_name = props.Get(
                "org.freedesktop.NetworkManager.Device", "Interface"
            )
            return str(iface_name) == self.wifi_iface
        except Exception:
            return True

    def _current_ssid_or_none(self) -> str | None:  # pragma: no cover
        """현재 wifi_iface 에 연결된 SSID (best-effort, 실패 시 None)."""
        try:
            import dbus
            bus = dbus.SystemBus()
            nm = bus.get_object(
                "org.freedesktop.NetworkManager",
                "/org/freedesktop/NetworkManager",
            )
            nm_iface = dbus.Interface(nm, "org.freedesktop.NetworkManager")
            for dev_path in nm_iface.GetDevices():
                obj = bus.get_object("org.freedesktop.NetworkManager", dev_path)
                props = dbus.Interface(obj, "org.freedesktop.DBus.Properties")
                iface_name = props.Get(
                    "org.freedesktop.NetworkManager.Device", "Interface"
                )
                if str(iface_name) != self.wifi_iface:
                    continue
                ap_path = props.Get(
                    "org.freedesktop.NetworkManager.Device.Wireless",
                    "ActiveAccessPoint",
                )
                if not ap_path or str(ap_path) == "/":
                    return None
                ap_obj = bus.get_object("org.freedesktop.NetworkManager", ap_path)
                ap_props = dbus.Interface(ap_obj, "org.freedesktop.DBus.Properties")
                ssid_bytes = ap_props.Get(
                    "org.freedesktop.NetworkManager.AccessPoint", "Ssid"
                )
                # ssid_bytes 는 dbus.Array of dbus.Byte
                try:
                    return bytes(int(b) for b in ssid_bytes).decode(
                        "utf-8", errors="replace"
                    )
                except Exception:
                    return None
            return None
        except Exception:
            return None

    def _dispatch(self, event_name: str, data: dict) -> None:  # pragma: no cover
        """asyncio 메인 루프에 코루틴 투입."""
        loop = self._loop
        if loop is None or loop.is_closed():
            logger.debug("NetworkMonitor: no asyncio loop, drop event %s", event_name)
            return
        try:
            asyncio.run_coroutine_threadsafe(self.on_event(event_name, data), loop)
        except Exception:
            logger.exception("NetworkMonitor: dispatch failed for %s", event_name)


__all__: Sequence[str] = ("NetworkMonitor", "EventCallback")
