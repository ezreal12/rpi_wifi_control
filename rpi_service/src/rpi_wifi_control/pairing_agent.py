"""pairing_agent.py — BlueZ org.bluez.Agent1 in-process 구현.

목적: 헤드리스 RPi에서 폰이 페어링/재연결될 때 BlueZ가 호출하는
Agent1 메서드를 자체적으로 처리하여 외부 bt-agent 데몬 없이도
Just-Works 페어링 + 자동 신뢰(Trusted=True) 부여를 수행한다.

핵심 흐름:
1. start() — SystemBus 획득 → AgentManager1.RegisterAgent(path, "NoInputNoOutput")
   + RequestDefaultAgent(path) 호출.
2. BlueZ가 페어링 이벤트 시 Agent1 메서드를 D-Bus로 호출 → 본 객체의 메서드 실행.
3. Just-Works 정책: RequestConfirmation/RequestAuthorization/AuthorizeService는
   조용히 수락(None 반환)하며, 동시에 Device1.Trusted=True를 설정해
   재부팅 후에도 폰이 자동 재연결되도록 한다.
4. 안전망 — Device1.PropertiesChanged 시그널을 구독하여 Paired 가 false→true 로
   전환되는 순간 자동으로 Trusted=True 를 설정한다. NoInputNoOutput Just-Works
   조합에서 BlueZ/커널이 Agent1 메서드 콜 없이 페어링을 자동 완료하는 경우의
   백업 경로다.

WHY (디자인 결정):
- spp_server.py와 동일한 SystemBus + GLib MainLoop 스레드를 공유한다고 가정한다.
  단, AgentManager1 호출 자체는 동기 D-Bus call이므로 외부 GLib 루프가 없어도
  RegisterAgent는 즉시 완료된다. 이후 BlueZ로부터의 inbound 메서드 콜은
  GLib MainLoop이 dispatch한다 (spp_server가 이미 띄운 루프 활용).
- Agent1은 별도의 객체 path("/org/bluez/wifi_control_agent")에 export된다.
- Trusted=True 설정 실패는 무시한다 — 페어링 자체는 성공시키는 것이 우선.
"""
from __future__ import annotations

import logging
from typing import Any

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 상수
# ---------------------------------------------------------------------------
AGENT_PATH = "/org/bluez/wifi_control_agent"
CAPABILITY = "NoInputNoOutput"

AGENT_MANAGER_IFACE = "org.bluez.AgentManager1"
AGENT1_IFACE = "org.bluez.Agent1"
DEVICE1_IFACE = "org.bluez.Device1"
PROPERTIES_IFACE = "org.freedesktop.DBus.Properties"
BLUEZ_BUS = "org.bluez"
BLUEZ_ROOT_PATH = "/org/bluez"


# ---------------------------------------------------------------------------
# Agent1 D-Bus 객체
# ---------------------------------------------------------------------------
class PairingAgent(dbus.service.Object):
    """org.bluez.Agent1 + 등록/해제 헬퍼를 단일 클래스로 노출.

    dbus.service.Object를 상속받아 BlueZ가 호출할 메서드를 export한다.
    start()/stop()는 동기 메서드(이미 spp_server가 GLib MainLoop을 운용 중이라는
    전제) — main.py에서 await 하지 않고 호출한다.
    """

    def __init__(self) -> None:
        # SystemBus는 start()에서 획득해 dbus.service.Object를 초기화한다.
        # __init__ 단계에서는 super().__init__를 호출하지 않고, start()에서
        # 객체를 다시 빌드하는 대신 _bus_name을 해결한 뒤 super().__init__를
        # 한 번만 호출하기 위해 lazy 초기화를 사용한다.
        self._bus: dbus.SystemBus | None = None
        self._agent_manager: dbus.Interface | None = None
        self._registered: bool = False
        self._initialized: bool = False
        # PropertiesChanged 시그널 매치 핸들러 — start()에서 등록.
        # Just-Works가 커널 레벨에서 자동 완료되어 Agent1 메서드를 우회한
        # 케이스의 안전망. stop() 시 remove() 호출로 정리.
        self._sig_match: Any = None

    # -----------------------------------------------------------------
    # Public lifecycle
    # -----------------------------------------------------------------
    def start(self) -> None:
        """SystemBus + Agent1 export + RegisterAgent + RequestDefaultAgent."""
        # spp_server가 set_as_default(True)를 이미 호출했더라도 idempotent.
        DBusGMainLoop(set_as_default=True)

        self._bus = dbus.SystemBus()

        # dbus.service.Object 초기화는 한 번만 수행.
        if not self._initialized:
            dbus.service.Object.__init__(self, self._bus, AGENT_PATH)
            self._initialized = True

        self._agent_manager = dbus.Interface(
            self._bus.get_object(BLUEZ_BUS, BLUEZ_ROOT_PATH),
            AGENT_MANAGER_IFACE,
        )

        try:
            self._agent_manager.RegisterAgent(AGENT_PATH, CAPABILITY)
            logger.info(
                "Agent registered: path=%s capability=%s", AGENT_PATH, CAPABILITY,
            )
        except dbus.DBusException:
            logger.exception("RegisterAgent failed")
            raise

        try:
            self._agent_manager.RequestDefaultAgent(AGENT_PATH)
            logger.info("RequestDefaultAgent OK: path=%s", AGENT_PATH)
        except dbus.DBusException:
            # default agent 설정 실패 시에도 RegisterAgent는 살아있으므로
            # 즉시 unregister 시도 후 예외 전파.
            logger.exception("RequestDefaultAgent failed — rolling back")
            try:
                self._agent_manager.UnregisterAgent(AGENT_PATH)
            except dbus.DBusException:
                logger.debug("rollback UnregisterAgent failed", exc_info=True)
            raise

        # PropertiesChanged 시그널 구독 — Paired false→true 전환 시 안전망.
        # NoInputNoOutput Just-Works가 Agent1 메서드를 우회하여 자동 페어링되는
        # 케이스에서 Trusted=True 를 보장하기 위함.
        try:
            self._sig_match = self._bus.add_signal_receiver(
                self._on_properties_changed,
                dbus_interface=PROPERTIES_IFACE,
                signal_name="PropertiesChanged",
                arg0=DEVICE1_IFACE,
                path_keyword="path",
            )
            logger.info(
                "Subscribed to Device1 PropertiesChanged signal (Paired safety net)",
            )
        except Exception:
            # 시그널 구독 실패는 치명적이지 않음 — Agent1 메서드 경로가 우선.
            logger.exception("PropertiesChanged signal subscription failed (continuing)")
            self._sig_match = None

        self._registered = True
        logger.info("PairingAgent started")

    def stop(self) -> None:
        """UnregisterAgent + 객체 해제. 실패는 swallow."""
        if not self._registered:
            logger.debug("PairingAgent.stop called without active registration")
            return

        # PropertiesChanged 시그널 매치 정리 (mock 친화적 None 가드).
        if self._sig_match is not None:
            try:
                self._sig_match.remove()
                logger.debug("PropertiesChanged signal match removed")
            except Exception:
                logger.debug("signal match remove failed", exc_info=True)
            self._sig_match = None

        if self._agent_manager is not None:
            try:
                self._agent_manager.UnregisterAgent(AGENT_PATH)
                logger.info("Agent unregistered: path=%s", AGENT_PATH)
            except dbus.DBusException as e:
                logger.warning("UnregisterAgent failed: %s", e)

        try:
            self.remove_from_connection()
        except Exception:
            logger.debug("remove_from_connection failed", exc_info=True)

        self._registered = False
        self._agent_manager = None
        self._bus = None
        logger.info("PairingAgent stopped")

    # -----------------------------------------------------------------
    # 내부: Trusted=True 부여
    # -----------------------------------------------------------------
    def _trust_device(self, device_path: str) -> None:
        """Device1.Trusted = True 로 설정. 실패해도 raise 하지 않는다."""
        if self._bus is None:
            logger.warning("trust skipped: bus not available")
            return
        try:
            props = dbus.Interface(
                self._bus.get_object(BLUEZ_BUS, device_path),
                PROPERTIES_IFACE,
            )
            props.Set(DEVICE1_IFACE, "Trusted", dbus.Boolean(True))
            logger.info("device trusted: %s", device_path)
        except dbus.DBusException as e:
            # Trusted 실패는 로그만 — 페어링 자체는 진행시키는 정책.
            logger.warning("failed to set Trusted on %s: %s", device_path, e)
        except Exception:
            logger.exception("unexpected error setting Trusted on %s", device_path)

    # -----------------------------------------------------------------
    # PropertiesChanged 시그널 핸들러 — Paired 전환 자동 감지
    # -----------------------------------------------------------------
    def _on_properties_changed(
        self,
        interface: str,
        changed: dict,
        invalidated: list,
        path: str = "",
    ) -> None:
        """org.bluez.Device1 의 Paired false→true 전환 시 Trusted=True 설정.

        BlueZ + 커널이 NoInputNoOutput Just-Works 페어링을 Agent1 메서드 콜 없이
        자동 완료하는 케이스의 안전망. RequestConfirmation 등이 호출되지 않아도
        Paired 프로퍼티 변경 이벤트는 항상 발생하므로 이를 활용한다.
        """
        # 다른 인터페이스(Adapter1 등) 무시 — arg0 필터로 걸러지지만 방어적.
        if interface != DEVICE1_IFACE:
            return
        try:
            paired_changed = "Paired" in changed
            paired_value = bool(changed["Paired"]) if paired_changed else False
            if paired_changed and paired_value:
                logger.info(
                    "Auto-trusted device on Paired transition: path=%s", path,
                )
                self._trust_device(str(path))
        except Exception:
            # 핸들러에서 예외가 새어 나가면 GLib 루프가 멈출 수 있음 — 모두 swallow.
            logger.warning(
                "PropertiesChanged handler error (swallowed)", exc_info=True,
            )

    # -----------------------------------------------------------------
    # org.bluez.Agent1 인터페이스
    # -----------------------------------------------------------------
    @dbus.service.method(AGENT1_IFACE, in_signature="", out_signature="")
    def Release(self) -> None:  # noqa: N802 (D-Bus 이름 규약)
        """AgentManager1.UnregisterAgent 또는 BlueZ 종료 시 호출."""
        logger.info("Agent.Release")

    @dbus.service.method(AGENT1_IFACE, in_signature="o", out_signature="s")
    def RequestPinCode(self, device: Any) -> str:  # noqa: N802
        """레거시 PIN 요청 — NoInputNoOutput에서는 호출되면 안 되지만 fallback."""
        logger.warning("Agent.RequestPinCode (unexpected) device=%s", device)
        return "0000"

    @dbus.service.method(AGENT1_IFACE, in_signature="o", out_signature="u")
    def RequestPasskey(self, device: Any) -> int:  # noqa: N802
        """레거시 passkey 요청 — fallback only."""
        logger.warning("Agent.RequestPasskey (unexpected) device=%s", device)
        return dbus.UInt32(0)

    @dbus.service.method(AGENT1_IFACE, in_signature="os", out_signature="")
    def DisplayPinCode(self, device: Any, pincode: str) -> None:  # noqa: N802
        """PIN 표시 요청 — 디스플레이 없음, 로그만."""
        logger.info("Agent.DisplayPinCode device=%s pin=%s", device, pincode)

    @dbus.service.method(AGENT1_IFACE, in_signature="ouq", out_signature="")
    def DisplayPasskey(  # noqa: N802
        self, device: Any, passkey: int, entered: int,
    ) -> None:
        """Passkey 표시 요청 — 디스플레이 없음, 로그만."""
        logger.info(
            "Agent.DisplayPasskey device=%s passkey=%06u entered=%u",
            device,
            int(passkey),
            int(entered),
        )

    @dbus.service.method(AGENT1_IFACE, in_signature="ou", out_signature="")
    def RequestConfirmation(  # noqa: N802
        self, device: Any, passkey: int,
    ) -> None:
        """SSP Just-Works/Numeric Comparison 확인 요청 — 무조건 수락 + Trust."""
        logger.info(
            "Agent.RequestConfirmation device=%s passkey=%06u — auto-accept",
            device,
            int(passkey),
        )
        self._trust_device(str(device))
        # None 반환 = accept

    @dbus.service.method(AGENT1_IFACE, in_signature="o", out_signature="")
    def RequestAuthorization(self, device: Any) -> None:  # noqa: N802
        """페어링 없는 외부 디바이스 권한 요청 — 무조건 수락 + Trust."""
        logger.info(
            "Agent.RequestAuthorization device=%s — auto-accept", device,
        )
        self._trust_device(str(device))

    @dbus.service.method(AGENT1_IFACE, in_signature="os", out_signature="")
    def AuthorizeService(self, device: Any, uuid: str) -> None:  # noqa: N802
        """서비스(예: SPP) 접속 인가 요청 — 무조건 수락 + Trust."""
        logger.info(
            "Agent.AuthorizeService device=%s uuid=%s — auto-accept", device, uuid,
        )
        self._trust_device(str(device))

    @dbus.service.method(AGENT1_IFACE, in_signature="", out_signature="")
    def Cancel(self) -> None:  # noqa: N802
        """진행 중 요청 취소 — 로그만."""
        logger.info("Agent.Cancel")
