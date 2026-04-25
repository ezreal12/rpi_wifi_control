"""pairing_agent.py 단위 테스트.

테스트 범위:
- start() → AgentManager1.RegisterAgent("NoInputNoOutput") + RequestDefaultAgent 호출
- start() → Device1 PropertiesChanged 시그널 구독
- stop() → AgentManager1.UnregisterAgent 호출 + 시그널 매치 정리
- RequestConfirmation / RequestAuthorization / AuthorizeService → None 반환 + Trusted=True Set
- Trusted Set 호출 시 D-Bus 예외가 발생해도 raise 되지 않음
- 이미 다른 Agent가 등록된 경우 (start 실패) 예외 전파
- PropertiesChanged 핸들러: Paired true 전환 시 Trust, false/타 인터페이스 무시,
  trust 실패 시 swallow.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import dbus
import pytest

from rpi_wifi_control.pairing_agent import (
    AGENT_PATH,
    CAPABILITY,
    DEVICE1_IFACE,
    PROPERTIES_IFACE,
    PairingAgent,
)


# ---------------------------------------------------------------------------
# 헬퍼: SystemBus / dbus.Interface 모킹
# ---------------------------------------------------------------------------
def _patch_dbus(monkeypatch: pytest.MonkeyPatch):
    """dbus.SystemBus, dbus.Interface, dbus.service.Object 초기화를 모킹."""
    bus = MagicMock(name="SystemBus")
    agent_manager = MagicMock(name="AgentManager1")
    device_props = MagicMock(name="DeviceProps")

    # add_signal_receiver는 매치 객체(remove() 메서드 보유)를 반환해야 함.
    bus.add_signal_receiver.return_value = MagicMock(name="SignalMatch")

    # bus.get_object("org.bluez", "/org/bluez") → AgentManager 프록시
    # bus.get_object("org.bluez", device_path) → Device 프록시 (Properties용)
    def _get_object(service: str, path: str) -> MagicMock:
        proxy = MagicMock(name=f"proxy:{service}:{path}")
        return proxy

    bus.get_object.side_effect = _get_object

    # dbus.Interface 호출을 가로채서 IFACE에 맞춰 적절한 mock 반환
    def _iface(_proxy, iface_name):
        if iface_name == "org.bluez.AgentManager1":
            return agent_manager
        if iface_name == "org.freedesktop.DBus.Properties":
            return device_props
        return MagicMock(name=f"iface:{iface_name}")

    monkeypatch.setattr(
        "rpi_wifi_control.pairing_agent.dbus.SystemBus",
        lambda: bus,
    )
    monkeypatch.setattr(
        "rpi_wifi_control.pairing_agent.dbus.Interface",
        _iface,
    )
    # dbus.service.Object.__init__이 실제 D-Bus 등록을 시도하지 않도록 무력화
    monkeypatch.setattr(
        "rpi_wifi_control.pairing_agent.dbus.service.Object.__init__",
        lambda self, *a, **kw: None,
    )
    # remove_from_connection도 무력화
    monkeypatch.setattr(
        "rpi_wifi_control.pairing_agent.dbus.service.Object.remove_from_connection",
        lambda self: None,
    )

    return bus, agent_manager, device_props


def test_start_registers_agent_with_correct_capability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, agent_manager, _ = _patch_dbus(monkeypatch)
    agent = PairingAgent()

    agent.start()

    # RegisterAgent(path, "NoInputNoOutput")
    agent_manager.RegisterAgent.assert_called_once()
    args = agent_manager.RegisterAgent.call_args.args
    assert args[0] == AGENT_PATH
    assert args[1] == CAPABILITY == "NoInputNoOutput"

    # RequestDefaultAgent(path)
    agent_manager.RequestDefaultAgent.assert_called_once()
    assert agent_manager.RequestDefaultAgent.call_args.args[0] == AGENT_PATH


def test_stop_unregisters_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    _, agent_manager, _ = _patch_dbus(monkeypatch)
    agent = PairingAgent()

    agent.start()
    agent.stop()

    agent_manager.UnregisterAgent.assert_called_once()
    assert agent_manager.UnregisterAgent.call_args.args[0] == AGENT_PATH


def test_request_confirmation_accepts_and_trusts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, device_props = _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    result = agent.RequestConfirmation("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF", 123456)

    # accept = return None
    assert result is None
    # Trusted=True Set 호출
    device_props.Set.assert_called_once()
    args = device_props.Set.call_args.args
    assert args[0] == "org.bluez.Device1"
    assert args[1] == "Trusted"
    assert bool(args[2]) is True


def test_request_authorization_accepts_and_trusts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, device_props = _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    result = agent.RequestAuthorization("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF")

    assert result is None
    device_props.Set.assert_called_once()
    args = device_props.Set.call_args.args
    assert args[1] == "Trusted"
    assert bool(args[2]) is True


def test_authorize_service_accepts_and_trusts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, device_props = _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    result = agent.AuthorizeService(
        "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF",
        "00001101-0000-1000-8000-00805F9B34FB",
    )

    assert result is None
    device_props.Set.assert_called_once()
    args = device_props.Set.call_args.args
    assert args[1] == "Trusted"
    assert bool(args[2]) is True


def test_request_pin_code_returns_default(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    pin = agent.RequestPinCode("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF")
    assert pin == "0000"


def test_request_passkey_returns_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    passkey = agent.RequestPasskey("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF")
    assert int(passkey) == 0


def test_display_methods_do_not_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    # log-only 경로 — 예외 없이 완료
    agent.DisplayPinCode("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF", "0000")
    agent.DisplayPasskey("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF", 123456, 0)
    agent.Cancel()
    agent.Release()


def test_trust_failure_does_not_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    _, _, device_props = _patch_dbus(monkeypatch)
    # Properties.Set이 예외 던지도록 설정
    device_props.Set.side_effect = dbus.DBusException("simulated trust failure")
    agent = PairingAgent()
    agent.start()

    # 세 accept 메서드 모두 예외 없이 None 반환해야 함
    assert (
        agent.RequestConfirmation(
            "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF", 123456,
        )
        is None
    )
    assert (
        agent.RequestAuthorization("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF") is None
    )
    assert (
        agent.AuthorizeService(
            "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF",
            "00001101-0000-1000-8000-00805F9B34FB",
        )
        is None
    )


def test_start_failure_propagates(monkeypatch: pytest.MonkeyPatch) -> None:
    _, agent_manager, _ = _patch_dbus(monkeypatch)
    agent_manager.RegisterAgent.side_effect = dbus.DBusException(
        "org.bluez.Error.AlreadyExists",
    )
    agent = PairingAgent()

    with pytest.raises(dbus.DBusException):
        agent.start()


def test_stop_without_start_is_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_dbus(monkeypatch)
    agent = PairingAgent()
    # start 호출 전 stop — 예외 없이 통과
    agent.stop()


def test_stop_unregister_failure_does_not_raise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, agent_manager, _ = _patch_dbus(monkeypatch)
    agent_manager.UnregisterAgent.side_effect = dbus.DBusException("simulated")
    agent = PairingAgent()
    agent.start()
    # 예외 없이 완료
    agent.stop()


# ---------------------------------------------------------------------------
# PropertiesChanged 시그널 핸들러 테스트 (Just-Works 안전망)
# ---------------------------------------------------------------------------
def test_start_subscribes_to_properties_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """start() 시 add_signal_receiver가 올바른 인자로 호출되는지."""
    bus, _, _ = _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    bus.add_signal_receiver.assert_called_once()
    call = bus.add_signal_receiver.call_args
    # 첫 positional 인자는 핸들러 (bound method)
    assert callable(call.args[0])
    # 핸들러가 _on_properties_changed인지
    assert call.args[0] == agent._on_properties_changed
    # kwargs 검증
    assert call.kwargs["dbus_interface"] == PROPERTIES_IFACE
    assert call.kwargs["signal_name"] == "PropertiesChanged"
    assert call.kwargs["arg0"] == DEVICE1_IFACE
    assert call.kwargs["path_keyword"] == "path"


def test_stop_removes_signal_match(monkeypatch: pytest.MonkeyPatch) -> None:
    """stop() 시 시그널 매치의 remove()가 호출되어야 함."""
    bus, _, _ = _patch_dbus(monkeypatch)
    sig_match = MagicMock(name="SignalMatch")
    bus.add_signal_receiver.return_value = sig_match

    agent = PairingAgent()
    agent.start()
    agent.stop()

    sig_match.remove.assert_called_once()


def test_properties_changed_paired_true_sets_trusted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Paired False→True 전환 시 Trusted=True Set이 호출되어야 함."""
    _, _, device_props = _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()
    # 초기화 단계에서 device_props.Set이 호출되지 않았는지 (start 단독)
    assert device_props.Set.call_count == 0

    # 실제 BlueZ가 보낼 만한 PropertiesChanged 시그널 시뮬레이션
    agent._on_properties_changed(
        DEVICE1_IFACE,
        {"Paired": dbus.Boolean(True)},
        [],
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF",
    )

    device_props.Set.assert_called_once()
    args = device_props.Set.call_args.args
    assert args[0] == DEVICE1_IFACE
    assert args[1] == "Trusted"
    assert bool(args[2]) is True


def test_properties_changed_paired_false_no_action(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Paired=False 변경(unpaired 전환) 시 trust 호출 안 됨."""
    _, _, device_props = _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    agent._on_properties_changed(
        DEVICE1_IFACE,
        {"Paired": dbus.Boolean(False)},
        [],
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF",
    )

    device_props.Set.assert_not_called()


def test_properties_changed_other_property_no_action(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Paired 키가 아예 없는 변경(예: Connected만 변경) 시 trust 호출 안 됨."""
    _, _, device_props = _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    agent._on_properties_changed(
        DEVICE1_IFACE,
        {"Connected": dbus.Boolean(True)},
        [],
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF",
    )

    device_props.Set.assert_not_called()


def test_properties_changed_other_interface_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Adapter1 등 다른 인터페이스의 변경은 무시되어야 함."""
    _, _, device_props = _patch_dbus(monkeypatch)
    agent = PairingAgent()
    agent.start()

    agent._on_properties_changed(
        "org.bluez.Adapter1",
        {"Paired": dbus.Boolean(True)},  # Adapter1엔 Paired가 없지만 방어 검증
        [],
        path="/org/bluez/hci0",
    )

    device_props.Set.assert_not_called()


def test_properties_changed_trust_failure_no_raise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """trust 호출이 D-Bus 예외를 던져도 핸들러가 swallow 해야 함."""
    _, _, device_props = _patch_dbus(monkeypatch)
    device_props.Set.side_effect = dbus.DBusException("simulated trust failure")

    agent = PairingAgent()
    agent.start()

    # 핸들러에서 예외가 새어 나가지 않아야 함 (GLib 루프 보호)
    agent._on_properties_changed(
        DEVICE1_IFACE,
        {"Paired": dbus.Boolean(True)},
        [],
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF",
    )

    # Set은 시도되었어야 함
    device_props.Set.assert_called_once()
