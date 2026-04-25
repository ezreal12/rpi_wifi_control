"""로깅 설정 — stdout으로 출력하여 systemd journal이 자동 캡처.

systemd unit 파일(systemd/rpi-wifi-control.service)에서 다음 설정을 사용합니다:
    StandardOutput=journal
    StandardError=journal
    Environment=PYTHONUNBUFFERED=1

따라서 Python은 stdout/stderr에 그대로 쓰면 journal이 모두 캡처합니다.
타임스탬프는 journal이 자체 추가하지만, 디버깅 편의를 위해 로그 본문에도 포함합니다.
"""
from __future__ import annotations

import logging
import sys

# 표준 로그 포맷: 사람이 읽기 쉬운 형태
# 예: 2026-04-25 17:00:00 [INFO] rpi_wifi_control.main: 서비스 시작
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"


def _resolve_level(level: str | int) -> int:
    """레벨 문자열을 logging 모듈의 정수 레벨로 변환.

    잘못된 문자열이 들어와도 부팅을 막지 않고 INFO로 fallback.
    """
    if isinstance(level, int):
        return level
    if not isinstance(level, str):
        return logging.INFO
    upper = level.strip().upper()
    candidate = logging.getLevelName(upper)
    if isinstance(candidate, int):
        return candidate
    # getLevelName은 미상 문자열이면 "Level <N>" 형식의 str을 반환할 수 있음
    return logging.INFO


def setup_logging(level: str | int = "INFO") -> None:
    """루트 로거 설정. stdout 핸들러 등록.

    이미 핸들러가 있다면 재설정하지 않습니다 (테스트에서 setup_logging을
    여러 번 호출해도 안전하도록).

    Args:
        level: "DEBUG", "INFO", "WARNING", "ERROR" 등의 문자열,
               또는 logging.DEBUG 같은 정수.
    """
    root = logging.getLogger()
    resolved = _resolve_level(level)
    root.setLevel(resolved)

    # 이미 stdout 핸들러가 있으면 재추가하지 않음
    if any(
        isinstance(h, logging.StreamHandler) and getattr(h, "stream", None) is sys.stdout
        for h in root.handlers
    ):
        # 기존 핸들러의 레벨도 동기화
        for h in root.handlers:
            h.setLevel(resolved)
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(resolved)
    formatter = logging.Formatter(fmt=LOG_FORMAT, datefmt=LOG_DATEFMT)
    handler.setFormatter(formatter)
    root.addHandler(handler)


__all__ = ["setup_logging", "LOG_FORMAT", "LOG_DATEFMT"]
