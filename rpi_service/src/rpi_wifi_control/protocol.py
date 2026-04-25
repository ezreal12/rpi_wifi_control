"""NDJSON 메시지 프로토콜 — Request/Response/Event + 인/디코더.

design.md §4 메시지 프로토콜 명세에 따른 구현:
- 한 줄(LF 종료) = 한 JSON 객체 = 한 메시지
- UTF-8 인코딩
- 메시지 내부에 raw newline 금지 (JSON ensure_ascii=False는 사용 가능하지만
  json.dumps 기본 동작이 control 문자를 escape하므로 안전)

이 모듈은 양측(RPi/Android) 코드의 계약이므로 변경 금지.
또한 다른 RPi 서브시스템(spp_server, command_dispatcher 등)이
import해서 사용하는 공용 인프라이므로 외부 의존성을 두지 않습니다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Final

# --------------------------------------------------------------------------
# 메시지 모델 (frozen dataclass — 불변, 해시 가능)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Request:
    """클라이언트 → 서버 명령.

    Attributes:
        id:   클라이언트 생성 UUID (응답 매칭용).
        cmd:  명령 이름 (CMD_* 상수 사용).
        data: 명령별 페이로드. 없으면 빈 dict.
    """

    id: str
    cmd: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Response:
    """서버 → 클라이언트 응답.

    Attributes:
        id:    매칭되는 Request의 id.
        ok:    성공 여부.
        data:  성공 시 응답 페이로드. 실패 시 None.
        error: 실패 시 {"code": ERR_*, "message": str}. 성공 시 None.
    """

    id: str
    ok: bool
    data: dict[str, Any] | None = None
    error: dict[str, str] | None = None


@dataclass(frozen=True)
class Event:
    """서버 → 클라이언트 자발적 이벤트 (id 없음).

    Attributes:
        cmd:  이벤트 이름 (EVT_* 상수 사용).
        data: 이벤트 페이로드. 없으면 빈 dict.
    """

    cmd: str
    data: dict[str, Any] = field(default_factory=dict)


# 타입 alias — 외부에서 union 표기를 그대로 사용 가능 (Python 3.11+)
Message = Request | Response | Event


class ProtocolDecodeError(Exception):
    """JSON 파싱 실패 또는 메시지 스키마 불일치.

    spp_server와 command_dispatcher가 이 예외를 catch하여
    INVALID_REQUEST 에러 응답을 송신하는 데 사용합니다.
    """


# --------------------------------------------------------------------------
# 명령 카탈로그 (design.md §4.3) — Android 측 상수와 정확히 일치해야 함
# --------------------------------------------------------------------------

# 사용자 명령 (총 11개)
CMD_STATUS: Final = "STATUS"
CMD_SCAN: Final = "SCAN"
CMD_CONNECT_NEW: Final = "CONNECT_NEW"
CMD_LIST_PROFILES: Final = "LIST_PROFILES"
CMD_SWITCH_PROFILE: Final = "SWITCH_PROFILE"
CMD_FORGET_PROFILE: Final = "FORGET_PROFILE"
CMD_DISCONNECT: Final = "DISCONNECT"
CMD_RADIO: Final = "RADIO"
CMD_SYS_INFO: Final = "SYS_INFO"
CMD_REBOOT: Final = "REBOOT"
CMD_SHUTDOWN: Final = "SHUTDOWN"
CMD_NET_STATUS: Final = "NET_STATUS"

# Heartbeat (사용자 노출 X, 안드로이드가 10초마다 전송)
CMD_PING: Final = "PING"

ALL_COMMANDS: Final[frozenset[str]] = frozenset(
    {
        CMD_STATUS,
        CMD_SCAN,
        CMD_CONNECT_NEW,
        CMD_LIST_PROFILES,
        CMD_SWITCH_PROFILE,
        CMD_FORGET_PROFILE,
        CMD_DISCONNECT,
        CMD_RADIO,
        CMD_SYS_INFO,
        CMD_REBOOT,
        CMD_SHUTDOWN,
        CMD_NET_STATUS,
        CMD_PING,
    }
)

# 명령별 타임아웃 (design.md §4.6, 단위: 초)
COMMAND_TIMEOUTS: Final[dict[str, float]] = {
    # 5초 그룹: 즉시 응답 가능한 명령
    CMD_PING: 5.0,
    CMD_STATUS: 5.0,
    CMD_LIST_PROFILES: 5.0,
    CMD_NET_STATUS: 5.0,
    CMD_SYS_INFO: 5.0,
    CMD_RADIO: 5.0,
    CMD_DISCONNECT: 5.0,
    CMD_FORGET_PROFILE: 5.0,
    # 15초 그룹: WiFi 스캔
    CMD_SCAN: 15.0,
    # 30초 그룹: WiFi 연결 시도 (DHCP 포함)
    CMD_CONNECT_NEW: 30.0,
    CMD_SWITCH_PROFILE: 30.0,
    # REBOOT/SHUTDOWN: 즉시 응답 후 delay_seconds 뒤 실제 실행
    CMD_REBOOT: 5.0,
    CMD_SHUTDOWN: 5.0,
}


# --------------------------------------------------------------------------
# 이벤트 카탈로그 (design.md §4.4)
# --------------------------------------------------------------------------

EVT_WIFI_CONNECTING: Final = "WIFI_CONNECTING"
EVT_WIFI_CONNECTED: Final = "WIFI_CONNECTED"
EVT_WIFI_DISCONNECTED: Final = "WIFI_DISCONNECTED"
EVT_WIFI_RECONNECTED: Final = "WIFI_RECONNECTED"
EVT_SIGNAL_CHANGED: Final = "SIGNAL_CHANGED"
EVT_BYE: Final = "BYE"

ALL_EVENTS: Final[frozenset[str]] = frozenset(
    {
        EVT_WIFI_CONNECTING,
        EVT_WIFI_CONNECTED,
        EVT_WIFI_DISCONNECTED,
        EVT_WIFI_RECONNECTED,
        EVT_SIGNAL_CHANGED,
        EVT_BYE,
    }
)


# --------------------------------------------------------------------------
# 에러 코드 카탈로그 (design.md §4.5)
# --------------------------------------------------------------------------

ERR_INVALID_REQUEST: Final = "INVALID_REQUEST"
ERR_UNKNOWN_COMMAND: Final = "UNKNOWN_COMMAND"
ERR_MISSING_FIELD: Final = "MISSING_FIELD"
ERR_CONFIRMATION_REQUIRED: Final = "CONFIRMATION_REQUIRED"
ERR_WIFI_AUTH_FAILED: Final = "WIFI_AUTH_FAILED"
ERR_WIFI_TIMEOUT: Final = "WIFI_TIMEOUT"
ERR_PROFILE_NOT_FOUND: Final = "PROFILE_NOT_FOUND"
ERR_BUSY: Final = "BUSY"
ERR_PERMISSION_DENIED: Final = "PERMISSION_DENIED"
ERR_INTERNAL_ERROR: Final = "INTERNAL_ERROR"

ALL_ERROR_CODES: Final[frozenset[str]] = frozenset(
    {
        ERR_INVALID_REQUEST,
        ERR_UNKNOWN_COMMAND,
        ERR_MISSING_FIELD,
        ERR_CONFIRMATION_REQUIRED,
        ERR_WIFI_AUTH_FAILED,
        ERR_WIFI_TIMEOUT,
        ERR_PROFILE_NOT_FOUND,
        ERR_BUSY,
        ERR_PERMISSION_DENIED,
        ERR_INTERNAL_ERROR,
    }
)


# --------------------------------------------------------------------------
# 인코더 — Message → NDJSON 한 줄(끝에 \n) bytes
# --------------------------------------------------------------------------


def encode(message: Message) -> bytes:
    """Request/Response/Event를 NDJSON 한 줄 바이트로 직렬화.

    Args:
        message: Request, Response, Event 중 하나.

    Returns:
        UTF-8 인코딩된 JSON + 끝의 LF (b"\\n").
        한 줄은 trailing LF 포함.

    Raises:
        TypeError: message가 Request/Response/Event 인스턴스가 아닌 경우.

    Notes:
        - json.dumps의 기본 separators는 ", "와 ": "인데,
          이는 메시지에 약간의 패딩을 추가합니다. 본 구현은
          ensure_ascii=False(한글 그대로 보존)을 사용하지만 separators는 기본값 유지.
        - 제어 문자(\\n 등)는 json.dumps가 자동 escape하므로
          본문 내 raw newline은 발생할 수 없습니다 (NDJSON 프레이밍 안전).
    """
    if isinstance(message, Request):
        obj: dict[str, Any] = {
            "type": "request",
            "id": message.id,
            "cmd": message.cmd,
            "data": message.data,
        }
    elif isinstance(message, Response):
        obj = {
            "type": "response",
            "id": message.id,
            "ok": message.ok,
        }
        if message.ok:
            # 성공 응답: data만 (None이면 빈 dict로 전송)
            obj["data"] = message.data if message.data is not None else {}
        else:
            # 실패 응답: error만 (없으면 INTERNAL_ERROR로 fallback)
            obj["error"] = message.error if message.error is not None else {
                "code": ERR_INTERNAL_ERROR,
                "message": "unspecified error",
            }
    elif isinstance(message, Event):
        obj = {
            "type": "event",
            "cmd": message.cmd,
            "data": message.data,
        }
    else:
        raise TypeError(
            f"encode() expects Request/Response/Event, got {type(message).__name__}"
        )

    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return (line + "\n").encode("utf-8")


# --------------------------------------------------------------------------
# 디코더 — NDJSON 한 줄 → Message
# --------------------------------------------------------------------------


def _to_text(line: bytes | str) -> str:
    """입력을 UTF-8 텍스트로 정규화하고 trailing CR/LF를 제거."""
    if isinstance(line, bytes):
        try:
            text = line.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProtocolDecodeError(f"invalid UTF-8: {exc}") from exc
    elif isinstance(line, str):
        text = line
    else:
        raise ProtocolDecodeError(
            f"decode() expects bytes or str, got {type(line).__name__}"
        )

    # NDJSON 프레이밍의 trailing newline (LF 또는 CRLF) 제거
    text = text.rstrip("\r\n")
    if not text:
        raise ProtocolDecodeError("empty message")
    return text


def _require_str(obj: dict[str, Any], key: str, context: str) -> str:
    if key not in obj:
        raise ProtocolDecodeError(f"{context} missing required field: {key!r}")
    val = obj[key]
    if not isinstance(val, str):
        raise ProtocolDecodeError(
            f"{context} field {key!r} must be string, got {type(val).__name__}"
        )
    return val


def _require_bool(obj: dict[str, Any], key: str, context: str) -> bool:
    if key not in obj:
        raise ProtocolDecodeError(f"{context} missing required field: {key!r}")
    val = obj[key]
    if not isinstance(val, bool):
        raise ProtocolDecodeError(
            f"{context} field {key!r} must be bool, got {type(val).__name__}"
        )
    return val


def _optional_dict(obj: dict[str, Any], key: str, context: str) -> dict[str, Any]:
    """data 필드 검증: 있으면 반드시 dict, 없으면 빈 dict."""
    if key not in obj:
        return {}
    val = obj[key]
    if val is None:
        return {}
    if not isinstance(val, dict):
        raise ProtocolDecodeError(
            f"{context} field {key!r} must be object, got {type(val).__name__}"
        )
    return val


def _optional_error(obj: dict[str, Any]) -> dict[str, str] | None:
    """response.error 필드 검증."""
    if "error" not in obj or obj["error"] is None:
        return None
    err = obj["error"]
    if not isinstance(err, dict):
        raise ProtocolDecodeError(
            f"response error must be object, got {type(err).__name__}"
        )
    code = err.get("code")
    msg = err.get("message")
    if not isinstance(code, str) or not isinstance(msg, str):
        raise ProtocolDecodeError(
            "response error must have string 'code' and 'message'"
        )
    return {"code": code, "message": msg}


def decode(line: bytes | str) -> Message:
    """NDJSON 한 줄을 파싱하여 Request/Response/Event를 반환.

    Args:
        line: 한 메시지 (trailing newline 있어도 없어도 됨).
              bytes 또는 str 모두 허용.

    Returns:
        Request, Response, Event 중 하나.

    Raises:
        ProtocolDecodeError: JSON 파싱 실패, 스키마 불일치, 알 수 없는 type.
    """
    text = _to_text(line)

    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProtocolDecodeError(f"invalid JSON: {exc}") from exc

    if not isinstance(obj, dict):
        raise ProtocolDecodeError(
            f"top-level must be JSON object, got {type(obj).__name__}"
        )

    msg_type = obj.get("type")
    if not isinstance(msg_type, str):
        raise ProtocolDecodeError("missing or non-string 'type' field")

    if msg_type == "request":
        rid = _require_str(obj, "id", "request")
        cmd = _require_str(obj, "cmd", "request")
        data = _optional_dict(obj, "data", "request")
        return Request(id=rid, cmd=cmd, data=data)

    if msg_type == "response":
        rid = _require_str(obj, "id", "response")
        ok = _require_bool(obj, "ok", "response")
        data = _optional_dict(obj, "data", "response") if "data" in obj else None
        if data is None and ok:
            # 성공 응답에 data가 없을 수 있음
            data = None
        # 디코딩에서는 data가 명시적으로 있을 때만 dict, 없으면 None 유지
        if "data" not in obj:
            data = None
        error = _optional_error(obj)
        return Response(id=rid, ok=ok, data=data, error=error)

    if msg_type == "event":
        cmd = _require_str(obj, "cmd", "event")
        data = _optional_dict(obj, "data", "event")
        return Event(cmd=cmd, data=data)

    raise ProtocolDecodeError(f"unknown message type: {msg_type!r}")


# --------------------------------------------------------------------------
# 헬퍼 함수 — Response 생성 편의
# --------------------------------------------------------------------------


def make_error(code: str, message: str) -> dict[str, str]:
    """error 필드용 dict 생성."""
    return {"code": code, "message": message}


def make_response_ok(
    request_id: str,
    data: dict[str, Any] | None = None,
) -> Response:
    """성공 응답 생성.

    Args:
        request_id: 매칭되는 Request의 id.
        data:       응답 데이터. None이면 빈 dict로 전송됨.
    """
    return Response(id=request_id, ok=True, data=data, error=None)


def make_response_error(
    request_id: str,
    code: str,
    message: str,
) -> Response:
    """실패 응답 생성.

    Args:
        request_id: 매칭되는 Request의 id.
        code:       ERR_* 카탈로그 중 하나.
        message:    사용자 표시용 한국어 또는 영어 메시지.
    """
    return Response(
        id=request_id,
        ok=False,
        data=None,
        error=make_error(code, message),
    )


__all__ = [
    # 메시지 모델
    "Request",
    "Response",
    "Event",
    "Message",
    "ProtocolDecodeError",
    # 인/디코더
    "encode",
    "decode",
    # 헬퍼
    "make_error",
    "make_response_ok",
    "make_response_error",
    # 명령 카탈로그
    "CMD_STATUS",
    "CMD_SCAN",
    "CMD_CONNECT_NEW",
    "CMD_LIST_PROFILES",
    "CMD_SWITCH_PROFILE",
    "CMD_FORGET_PROFILE",
    "CMD_DISCONNECT",
    "CMD_RADIO",
    "CMD_SYS_INFO",
    "CMD_REBOOT",
    "CMD_SHUTDOWN",
    "CMD_NET_STATUS",
    "CMD_PING",
    "ALL_COMMANDS",
    "COMMAND_TIMEOUTS",
    # 이벤트 카탈로그
    "EVT_WIFI_CONNECTING",
    "EVT_WIFI_CONNECTED",
    "EVT_WIFI_DISCONNECTED",
    "EVT_WIFI_RECONNECTED",
    "EVT_SIGNAL_CHANGED",
    "EVT_BYE",
    "ALL_EVENTS",
    # 에러 코드
    "ERR_INVALID_REQUEST",
    "ERR_UNKNOWN_COMMAND",
    "ERR_MISSING_FIELD",
    "ERR_CONFIRMATION_REQUIRED",
    "ERR_WIFI_AUTH_FAILED",
    "ERR_WIFI_TIMEOUT",
    "ERR_PROFILE_NOT_FOUND",
    "ERR_BUSY",
    "ERR_PERMISSION_DENIED",
    "ERR_INTERNAL_ERROR",
    "ALL_ERROR_CODES",
]
