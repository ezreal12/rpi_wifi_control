"""Entry point for `python3 -m rpi_wifi_control`.

systemd 서비스가 ExecStart=/usr/bin/python3 -m rpi_wifi_control 으로 실행한다.
"""
from __future__ import annotations

from .main import main

if __name__ == "__main__":
    main()
