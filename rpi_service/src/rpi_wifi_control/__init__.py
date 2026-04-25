"""rpi_wifi_control — Bluetooth-controlled WiFi management for Raspberry Pi.

이 패키지는 안드로이드 앱과 Classic Bluetooth (SPP/RFCOMM)로 연결되어
Raspberry Pi의 WiFi 설정을 원격으로 제어하기 위한 서비스입니다.

주요 모듈:
    protocol: NDJSON 메시지 프로토콜 (Request/Response/Event)
    config:   설정 로드 (/etc/rpi-wifi-control/config.yaml)
    logging_config: 로깅 설정 (stdout → systemd journal)

상위 모듈(다른 에이전트가 작성):
    spp_server, command_dispatcher, wifi_controller,
    system_controller, network_monitor, event_broadcaster, main
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
