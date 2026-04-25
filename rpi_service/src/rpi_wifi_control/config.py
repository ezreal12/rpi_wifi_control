"""설정 로드 — /etc/rpi-wifi-control/config.yaml.

설정 파일이 없거나 PyYAML이 설치되지 않은 경우 기본값을 사용합니다.
설정 항목은 design.md §13의 install.sh 단계와 일치합니다.

설정 키 (YAML):
    bt_alias:        Bluetooth alias (페어링 화면에 표시되는 이름)
    log_level:       Python logging 레벨 (DEBUG/INFO/WARNING/ERROR)
    wifi_interface:  WiFi 인터페이스명 (기본 wlan0)
    service_version: 서비스 버전 (SYS_INFO 응답에 포함)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# 설치 스크립트(install.sh)가 작성하는 표준 위치
DEFAULT_CONFIG_PATH = Path("/etc/rpi-wifi-control/config.yaml")


@dataclass(frozen=True)
class Config:
    """런타임 설정. install.sh가 생성한 YAML 파일에서 로드.

    Attributes:
        bt_alias:        Bluetooth alias 이름. 페어링 시 안드로이드에 표시됨.
        log_level:       Python logging 레벨 문자열.
        wifi_interface:  NetworkManager가 관리할 WiFi 인터페이스명.
        service_version: 서비스 버전 (SYS_INFO 응답).
    """

    bt_alias: str = "RPi-WiFi-Control"
    log_level: str = "INFO"
    wifi_interface: str = "wlan0"
    service_version: str = "0.1.0"


def _try_import_yaml() -> Any:
    """PyYAML 동적 import. 설치 안 되어 있으면 None.

    PyYAML은 RPi OS Bookworm에 `python3-yaml` 시스템 패키지로 보통 설치되어 있지만,
    개발/테스트 환경에서는 없을 수 있어 graceful fallback을 보장합니다.
    """
    try:
        import yaml  # type: ignore[import-untyped]

        return yaml
    except ImportError:
        logger.warning(
            "PyYAML not available; config file will be ignored. "
            "Install python3-yaml on Raspberry Pi OS."
        )
        return None


def _coerce_value(field_name: str, raw: Any, default: Any) -> Any:
    """YAML에서 읽은 값을 dataclass 필드 타입에 맞게 변환.

    설정 파일의 사용자 실수에 강건하도록, 잘못된 타입은 경고 로그 후 기본값 사용.
    """
    if raw is None:
        return default
    if not isinstance(raw, str) and isinstance(default, str):
        # log_level: 42 같은 비정상 입력은 거부하고 기본값 사용
        logger.warning(
            "config field %r has wrong type %s, expected str; using default %r",
            field_name,
            type(raw).__name__,
            default,
        )
        return default
    return raw


def load_config(path: Path | str = DEFAULT_CONFIG_PATH) -> Config:
    """설정 파일을 읽어 Config 객체로 반환.

    파일이 없거나 PyYAML이 없거나 파싱이 실패하면 기본값을 반환.
    절대로 예외를 던지지 않으며, 부팅 안정성을 우선합니다.

    Args:
        path: YAML 파일 경로. 기본값은 DEFAULT_CONFIG_PATH.

    Returns:
        Config 인스턴스. 항상 유효한 값을 가짐.
    """
    cfg_path = Path(path)
    if not cfg_path.exists():
        logger.info("config file not found at %s; using defaults", cfg_path)
        return Config()

    yaml = _try_import_yaml()
    if yaml is None:
        return Config()

    try:
        with cfg_path.open("r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
    except (OSError, yaml.YAMLError) as exc:
        logger.error("failed to read/parse %s: %s; using defaults", cfg_path, exc)
        return Config()

    if raw is None:
        # 빈 파일
        return Config()
    if not isinstance(raw, dict):
        logger.error(
            "config file %s top-level must be a mapping, got %s; using defaults",
            cfg_path,
            type(raw).__name__,
        )
        return Config()

    # 알려진 필드만 추출, 알 수 없는 키는 무시 (forward compat)
    defaults = Config()
    kwargs: dict[str, Any] = {}
    known_keys = {f.name for f in fields(Config)}
    for key, value in raw.items():
        if key not in known_keys:
            logger.warning("unknown config key %r in %s; ignored", key, cfg_path)
            continue
        kwargs[key] = _coerce_value(key, value, getattr(defaults, key))

    logger.info("loaded config from %s", cfg_path)
    return Config(**kwargs)


__all__ = ["Config", "DEFAULT_CONFIG_PATH", "load_config"]
