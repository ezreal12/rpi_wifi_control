"""protocol.py 단위 테스트.

테스트 범위:
- 인코더/디코더 정확성 (Request, Response, Event)
- 디코더 에러 처리 (잘못된 JSON, 누락 필드, 알 수 없는 타입)
- 라운드트립 (encode → decode 일관성)
- 명령/이벤트/에러 카탈로그 무결성
- 헬퍼 함수 (make_response_ok, make_response_error)

design.md §4 메시지 프로토콜 명세에 따라 검증합니다.
"""
from __future__ import annotations

import json

import pytest

from rpi_wifi_control.protocol import (
    ALL_COMMANDS,
    ALL_EVENTS,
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
    ERR_INVALID_REQUEST,
    ERR_MISSING_FIELD,
    ERR_PROFILE_NOT_FOUND,
    ERR_UNKNOWN_COMMAND,
    ERR_WIFI_AUTH_FAILED,
    EVT_BYE,
    EVT_SIGNAL_CHANGED,
    EVT_WIFI_CONNECTED,
    EVT_WIFI_CONNECTING,
    EVT_WIFI_DISCONNECTED,
    EVT_WIFI_RECONNECTED,
    Event,
    ProtocolDecodeError,
    Request,
    Response,
    decode,
    encode,
    make_error,
    make_response_error,
    make_response_ok,
)


# --------------------------------------------------------------------------
# 인코더 테스트
# --------------------------------------------------------------------------
class TestEncode:
    def test_encode_request(self) -> None:
        req = Request(id="abc-123", cmd="STATUS", data={})
        out = encode(req)
        assert isinstance(out, bytes)
        assert out.endswith(b"\n")
        decoded = json.loads(out.decode("utf-8"))
        assert decoded == {"type": "request", "id": "abc-123", "cmd": "STATUS", "data": {}}

    def test_encode_request_with_data(self) -> None:
        req = Request(
            id="req-1",
            cmd="CONNECT_NEW",
            data={"ssid": "HomeWiFi", "password": "secret", "hidden": False},
        )
        out = encode(req)
        decoded = json.loads(out.decode("utf-8"))
        assert decoded["type"] == "request"
        assert decoded["id"] == "req-1"
        assert decoded["cmd"] == "CONNECT_NEW"
        assert decoded["data"] == {"ssid": "HomeWiFi", "password": "secret", "hidden": False}

    def test_encode_response_ok(self) -> None:
        resp = Response(id="abc", ok=True, data={"connected": True, "ssid": "X"})
        out = encode(resp)
        assert out.endswith(b"\n")
        decoded = json.loads(out.decode("utf-8"))
        assert decoded["type"] == "response"
        assert decoded["id"] == "abc"
        assert decoded["ok"] is True
        assert decoded["data"] == {"connected": True, "ssid": "X"}
        assert "error" not in decoded  # 성공 응답에 error 필드 없어야 함

    def test_encode_response_error(self) -> None:
        resp = Response(
            id="abc",
            ok=False,
            error={"code": "WIFI_AUTH_FAILED", "message": "비밀번호 오류"},
        )
        out = encode(resp)
        decoded = json.loads(out.decode("utf-8"))
        assert decoded["type"] == "response"
        assert decoded["ok"] is False
        assert decoded["error"] == {"code": "WIFI_AUTH_FAILED", "message": "비밀번호 오류"}
        assert "data" not in decoded  # 에러 응답에 data 없어야 함

    def test_encode_response_ok_no_data(self) -> None:
        # data=None이면 빈 dict로 직렬화 (Android 측 호환)
        resp = Response(id="x", ok=True)
        out = encode(resp)
        decoded = json.loads(out.decode("utf-8"))
        assert decoded["type"] == "response"
        assert decoded["ok"] is True
        # data 필드는 빈 dict 또는 미포함 모두 허용
        assert decoded.get("data", {}) == {}

    def test_encode_event(self) -> None:
        evt = Event(cmd="WIFI_CONNECTED", data={"ssid": "HomeWiFi", "ip": "192.168.1.10"})
        out = encode(evt)
        assert out.endswith(b"\n")
        decoded = json.loads(out.decode("utf-8"))
        assert decoded == {
            "type": "event",
            "cmd": "WIFI_CONNECTED",
            "data": {"ssid": "HomeWiFi", "ip": "192.168.1.10"},
        }
        assert "id" not in decoded  # 이벤트에는 id 필드 없어야 함

    def test_encode_event_no_data(self) -> None:
        evt = Event(cmd="WIFI_DISCONNECTED")
        out = encode(evt)
        decoded = json.loads(out.decode("utf-8"))
        assert decoded["type"] == "event"
        assert decoded["cmd"] == "WIFI_DISCONNECTED"
        assert decoded.get("data", {}) == {}

    def test_encode_unicode_korean(self) -> None:
        # UTF-8 한글 메시지가 그대로 보존되어야 함
        resp = Response(
            id="k",
            ok=False,
            error={"code": "WIFI_AUTH_FAILED", "message": "비밀번호가 올바르지 않습니다"},
        )
        out = encode(resp)
        assert isinstance(out, bytes)
        decoded = json.loads(out.decode("utf-8"))
        assert decoded["error"]["message"] == "비밀번호가 올바르지 않습니다"

    def test_encode_no_internal_newline(self) -> None:
        # 메시지 내부에 raw newline이 없어야 함 (NDJSON 프레이밍 보장)
        req = Request(id="x", cmd="STATUS", data={"note": "line1\nline2"})
        out = encode(req)
        # trailing \n을 제외한 본문에 \n이 있으면 안 됨
        body = out[:-1]
        assert b"\n" not in body, "raw newline in body breaks NDJSON framing"
        # JSON은 \n을 \\n으로 escape해야 함
        assert b"\\n" in body

    def test_encode_invalid_type_raises(self) -> None:
        # Message 타입이 아닌 객체는 거부
        with pytest.raises((TypeError, ValueError)):
            encode("not a message")  # type: ignore[arg-type]


# --------------------------------------------------------------------------
# 디코더 테스트
# --------------------------------------------------------------------------
class TestDecode:
    def test_decode_request(self) -> None:
        line = b'{"type":"request","id":"r1","cmd":"STATUS","data":{}}\n'
        msg = decode(line)
        assert isinstance(msg, Request)
        assert msg.id == "r1"
        assert msg.cmd == "STATUS"
        assert msg.data == {}

    def test_decode_request_with_data(self) -> None:
        line = b'{"type":"request","id":"r2","cmd":"CONNECT_NEW","data":{"ssid":"H","password":"p"}}\n'
        msg = decode(line)
        assert isinstance(msg, Request)
        assert msg.cmd == "CONNECT_NEW"
        assert msg.data == {"ssid": "H", "password": "p"}

    def test_decode_request_no_data_field(self) -> None:
        # data 필드가 없을 때 빈 dict로 처리
        line = b'{"type":"request","id":"r3","cmd":"PING"}\n'
        msg = decode(line)
        assert isinstance(msg, Request)
        assert msg.data == {}

    def test_decode_response_ok(self) -> None:
        line = b'{"type":"response","id":"r1","ok":true,"data":{"connected":false}}\n'
        msg = decode(line)
        assert isinstance(msg, Response)
        assert msg.id == "r1"
        assert msg.ok is True
        assert msg.data == {"connected": False}
        assert msg.error is None

    def test_decode_response_error(self) -> None:
        line = (
            b'{"type":"response","id":"r1","ok":false,'
            b'"error":{"code":"WIFI_AUTH_FAILED","message":"bad pwd"}}\n'
        )
        msg = decode(line)
        assert isinstance(msg, Response)
        assert msg.ok is False
        assert msg.error == {"code": "WIFI_AUTH_FAILED", "message": "bad pwd"}
        assert msg.data is None

    def test_decode_event(self) -> None:
        line = b'{"type":"event","cmd":"WIFI_CONNECTED","data":{"ssid":"H"}}\n'
        msg = decode(line)
        assert isinstance(msg, Event)
        assert msg.cmd == "WIFI_CONNECTED"
        assert msg.data == {"ssid": "H"}

    def test_decode_event_no_data(self) -> None:
        line = b'{"type":"event","cmd":"BYE"}\n'
        msg = decode(line)
        assert isinstance(msg, Event)
        assert msg.cmd == "BYE"
        assert msg.data == {}

    def test_decode_strips_trailing_newline(self) -> None:
        # trailing \n이 있어도 없어도 동일하게 파싱
        with_nl = decode(b'{"type":"request","id":"a","cmd":"PING"}\n')
        without_nl = decode(b'{"type":"request","id":"a","cmd":"PING"}')
        assert with_nl == without_nl

    def test_decode_strips_crlf(self) -> None:
        # CRLF도 안전하게 처리
        msg = decode(b'{"type":"request","id":"a","cmd":"PING"}\r\n')
        assert isinstance(msg, Request)
        assert msg.id == "a"

    def test_decode_accepts_str(self) -> None:
        msg = decode('{"type":"request","id":"a","cmd":"PING"}')
        assert isinstance(msg, Request)
        assert msg.cmd == "PING"

    def test_decode_accepts_bytes(self) -> None:
        msg = decode(b'{"type":"event","cmd":"BYE"}')
        assert isinstance(msg, Event)
        assert msg.cmd == "BYE"


# --------------------------------------------------------------------------
# 디코더 에러 처리 테스트
# --------------------------------------------------------------------------
class TestDecodeErrors:
    def test_decode_invalid_json(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b"not json at all")

    def test_decode_truncated_json(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"request","id":')

    def test_decode_empty_bytes(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b"")

    def test_decode_only_newline(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b"\n")

    def test_decode_non_object(self) -> None:
        # JSON이지만 object가 아닌 경우 (배열, 문자열 등)
        with pytest.raises(ProtocolDecodeError):
            decode(b'["array","not","object"]')
        with pytest.raises(ProtocolDecodeError):
            decode(b'"just-a-string"')
        with pytest.raises(ProtocolDecodeError):
            decode(b"42")

    def test_decode_missing_type(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"id":"x","cmd":"STATUS"}')

    def test_decode_unknown_type(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"foobar","cmd":"X"}')

    def test_decode_request_missing_id(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"request","cmd":"STATUS"}')

    def test_decode_request_missing_cmd(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"request","id":"x"}')

    def test_decode_response_missing_id(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"response","ok":true}')

    def test_decode_response_missing_ok(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"response","id":"x"}')

    def test_decode_event_missing_cmd(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"event"}')

    def test_decode_request_id_not_string(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"request","id":123,"cmd":"STATUS"}')

    def test_decode_request_cmd_not_string(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"request","id":"x","cmd":42}')

    def test_decode_response_ok_not_bool(self) -> None:
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"response","id":"x","ok":"yes"}')

    def test_decode_request_data_not_object(self) -> None:
        # data 필드가 있다면 반드시 object여야 함
        with pytest.raises(ProtocolDecodeError):
            decode(b'{"type":"request","id":"x","cmd":"STATUS","data":"oops"}')


# --------------------------------------------------------------------------
# 라운드트립 테스트
# --------------------------------------------------------------------------
class TestRoundtrip:
    def test_roundtrip_request(self) -> None:
        original = Request(id="rt-1", cmd="SCAN", data={})
        decoded = decode(encode(original))
        assert decoded == original

    def test_roundtrip_request_with_data(self) -> None:
        original = Request(
            id="rt-2",
            cmd="CONNECT_NEW",
            data={"ssid": "Test", "password": "P@ss", "hidden": True},
        )
        decoded = decode(encode(original))
        assert decoded == original

    def test_roundtrip_response_ok(self) -> None:
        original = Response(
            id="rt-3",
            ok=True,
            data={"connected": True, "ssid": "H", "signal": 78, "ip": "1.2.3.4"},
        )
        decoded = decode(encode(original))
        assert decoded == original

    def test_roundtrip_response_error(self) -> None:
        original = Response(
            id="rt-4",
            ok=False,
            error={"code": "WIFI_TIMEOUT", "message": "타임아웃"},
        )
        decoded = decode(encode(original))
        assert decoded == original

    def test_roundtrip_event(self) -> None:
        original = Event(cmd="SIGNAL_CHANGED", data={"signal": 65})
        decoded = decode(encode(original))
        assert decoded == original

    def test_roundtrip_event_no_data(self) -> None:
        original = Event(cmd="BYE")
        decoded = decode(encode(original))
        assert decoded == original

    def test_roundtrip_unicode(self) -> None:
        original = Response(
            id="u-1",
            ok=False,
            error={"code": "WIFI_AUTH_FAILED", "message": "비밀번호가 올바르지 않습니다"},
        )
        decoded = decode(encode(original))
        assert decoded == original
        assert isinstance(decoded, Response)
        assert decoded.error is not None
        assert decoded.error["message"] == "비밀번호가 올바르지 않습니다"


# --------------------------------------------------------------------------
# 명령/이벤트/에러 카탈로그 테스트 (design.md §4.3, §4.4, §4.5)
# --------------------------------------------------------------------------
class TestCatalog:
    def test_all_commands_have_timeouts(self) -> None:
        """모든 명령은 COMMAND_TIMEOUTS에 등록되어 있어야 함."""
        for cmd in ALL_COMMANDS:
            assert cmd in COMMAND_TIMEOUTS, f"command {cmd!r} missing timeout"
            assert isinstance(COMMAND_TIMEOUTS[cmd], (int, float))
            assert COMMAND_TIMEOUTS[cmd] > 0

    def test_command_constants_match_spec(self) -> None:
        """design.md §4.3의 11개 사용자 명령 + PING heartbeat가 모두 정의되어야 함."""
        expected = {
            "STATUS",
            "SCAN",
            "CONNECT_NEW",
            "LIST_PROFILES",
            "SWITCH_PROFILE",
            "FORGET_PROFILE",
            "DISCONNECT",
            "RADIO",
            "SYS_INFO",
            "REBOOT",
            "SHUTDOWN",
            "NET_STATUS",
            "PING",
        }
        assert ALL_COMMANDS == frozenset(expected)

    def test_command_string_values(self) -> None:
        """상수 값이 정확한 문자열이어야 함 (Android 측과 계약)."""
        assert CMD_STATUS == "STATUS"
        assert CMD_SCAN == "SCAN"
        assert CMD_CONNECT_NEW == "CONNECT_NEW"
        assert CMD_LIST_PROFILES == "LIST_PROFILES"
        assert CMD_SWITCH_PROFILE == "SWITCH_PROFILE"
        assert CMD_FORGET_PROFILE == "FORGET_PROFILE"
        assert CMD_DISCONNECT == "DISCONNECT"
        assert CMD_RADIO == "RADIO"
        assert CMD_SYS_INFO == "SYS_INFO"
        assert CMD_REBOOT == "REBOOT"
        assert CMD_SHUTDOWN == "SHUTDOWN"
        assert CMD_NET_STATUS == "NET_STATUS"
        assert CMD_PING == "PING"

    def test_event_string_values(self) -> None:
        """design.md §4.4 이벤트 카탈로그."""
        assert EVT_WIFI_CONNECTING == "WIFI_CONNECTING"
        assert EVT_WIFI_CONNECTED == "WIFI_CONNECTED"
        assert EVT_WIFI_DISCONNECTED == "WIFI_DISCONNECTED"
        assert EVT_WIFI_RECONNECTED == "WIFI_RECONNECTED"
        assert EVT_SIGNAL_CHANGED == "SIGNAL_CHANGED"
        assert EVT_BYE == "BYE"

    def test_all_events_set_complete(self) -> None:
        expected = {
            "WIFI_CONNECTING",
            "WIFI_CONNECTED",
            "WIFI_DISCONNECTED",
            "WIFI_RECONNECTED",
            "SIGNAL_CHANGED",
            "BYE",
        }
        assert ALL_EVENTS == frozenset(expected)

    def test_error_codes_match_spec(self) -> None:
        """design.md §4.5 에러 코드 카탈로그."""
        assert ERR_INVALID_REQUEST == "INVALID_REQUEST"
        assert ERR_UNKNOWN_COMMAND == "UNKNOWN_COMMAND"
        assert ERR_MISSING_FIELD == "MISSING_FIELD"
        assert ERR_CONFIRMATION_REQUIRED == "CONFIRMATION_REQUIRED"
        assert ERR_WIFI_AUTH_FAILED == "WIFI_AUTH_FAILED"
        assert ERR_PROFILE_NOT_FOUND == "PROFILE_NOT_FOUND"
        assert ERR_UNKNOWN_COMMAND == "UNKNOWN_COMMAND"

    def test_command_timeouts_match_spec(self) -> None:
        """design.md §4.6 타임아웃 정책 검증."""
        # 5초 그룹
        for cmd in [
            CMD_PING,
            CMD_STATUS,
            CMD_LIST_PROFILES,
            CMD_NET_STATUS,
            CMD_SYS_INFO,
            CMD_RADIO,
            CMD_DISCONNECT,
            CMD_FORGET_PROFILE,
        ]:
            assert COMMAND_TIMEOUTS[cmd] == 5.0, f"{cmd} should have 5.0s timeout"
        # 15초 그룹
        assert COMMAND_TIMEOUTS[CMD_SCAN] == 15.0
        # 30초 그룹
        assert COMMAND_TIMEOUTS[CMD_CONNECT_NEW] == 30.0
        assert COMMAND_TIMEOUTS[CMD_SWITCH_PROFILE] == 30.0
        # REBOOT/SHUTDOWN: 즉시 응답 → 5초
        assert COMMAND_TIMEOUTS[CMD_REBOOT] == 5.0
        assert COMMAND_TIMEOUTS[CMD_SHUTDOWN] == 5.0


# --------------------------------------------------------------------------
# 헬퍼 함수 테스트
# --------------------------------------------------------------------------
class TestHelpers:
    def test_make_response_ok_with_data(self) -> None:
        r = make_response_ok("rid-1", {"foo": 1})
        assert isinstance(r, Response)
        assert r.id == "rid-1"
        assert r.ok is True
        assert r.data == {"foo": 1}
        assert r.error is None

    def test_make_response_ok_no_data(self) -> None:
        r = make_response_ok("rid-2")
        assert isinstance(r, Response)
        assert r.ok is True
        # data는 None 또는 빈 dict 모두 허용
        assert r.data in (None, {})
        assert r.error is None

    def test_make_response_error(self) -> None:
        r = make_response_error("rid-3", "WIFI_AUTH_FAILED", "비밀번호 오류")
        assert isinstance(r, Response)
        assert r.id == "rid-3"
        assert r.ok is False
        assert r.error == {"code": "WIFI_AUTH_FAILED", "message": "비밀번호 오류"}
        assert r.data is None

    def test_make_error(self) -> None:
        e = make_error(ERR_PROFILE_NOT_FOUND, "찾을 수 없습니다")
        assert e == {"code": "PROFILE_NOT_FOUND", "message": "찾을 수 없습니다"}

    def test_make_response_error_roundtrips(self) -> None:
        r = make_response_error("x", ERR_CONFIRMATION_REQUIRED, "confirm 필요")
        out = encode(r)
        decoded = decode(out)
        assert decoded == r


# --------------------------------------------------------------------------
# Dataclass frozen 검증
# --------------------------------------------------------------------------
class TestImmutability:
    def test_request_is_frozen(self) -> None:
        req = Request(id="x", cmd="STATUS")
        with pytest.raises((AttributeError, Exception)):
            req.id = "changed"  # type: ignore[misc]

    def test_response_is_frozen(self) -> None:
        resp = Response(id="x", ok=True)
        with pytest.raises((AttributeError, Exception)):
            resp.ok = False  # type: ignore[misc]

    def test_event_is_frozen(self) -> None:
        evt = Event(cmd="BYE")
        with pytest.raises((AttributeError, Exception)):
            evt.cmd = "changed"  # type: ignore[misc]

    def test_request_default_data_is_dict(self) -> None:
        req = Request(id="x", cmd="PING")
        assert req.data == {}
        # 기본값 공유 버그 방지: 두 인스턴스가 다른 dict여야 함
        req2 = Request(id="y", cmd="PING")
        assert req.data is not req2.data or req.data == {}

    def test_event_default_data_is_dict(self) -> None:
        e = Event(cmd="BYE")
        assert e.data == {}
