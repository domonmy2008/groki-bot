# SPDX-FileCopyrightText: 2026 Joseph Zhou
# SPDX-License-Identifier: MIT
"""Enforce gateway safety defaults and MIT license invariants."""

from __future__ import annotations

from pathlib import Path

from stackchan_mcp import gbot_http_proxy
from stackchan_mcp.gateway import Gateway
from stackchan_mcp.voice_tools import (
    device_tools_enabled,
    grokbot_enabled,
    mac_control_enabled,
)

GATEWAY_ROOT = Path(__file__).resolve().parents[1]


def test_opt_in_features_default_off(monkeypatch):
    for var in (
        "STACKCHAN_MAC_CONTROL",
        "STACKCHAN_GEMINI_DEVICE_TOOLS",
        "STACKCHAN_USB_TRANSPORT",
        "STACKCHAN_USB_DISABLE",
        "STACKCHAN_TOOL_BOT",
    ):
        monkeypatch.delenv(var, raising=False)

    assert mac_control_enabled() is False
    assert device_tools_enabled() is False
    assert grokbot_enabled() is False

    gw = Gateway()
    assert gw.usb_transport is None


def test_gbot_http_proxy_binds_loopback_only():
    assert gbot_http_proxy.HOST == "127.0.0.1"


def test_gateway_license_remains_mit():
    license_text = (GATEWAY_ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in license_text
    assert "Permission is hereby granted, free of charge" in license_text

    pyproject = (GATEWAY_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'license = "MIT"' in pyproject
