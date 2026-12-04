# SPDX-FileCopyrightText: 2026 Joseph Zhou
# SPDX-License-Identifier: MIT
"""Shared fixed-enum voice health error codes.

Kept independent of provider implementations so HTTP/status layers
(`capture_server`, `debug_status`) never need to import provider modules.
"""

from __future__ import annotations

ACTION_REQUIRED_VOICE_ERRORS: frozenset[str] = frozenset(
    {
        "login_unavailable",
        "login_expired_open_grok_bot",
        "unsupported_storage",
        "upstream_http_401",
        "upstream_http_403",
    }
)

BRIDGE_SAFE_VOICE_ERRORS: frozenset[str] = ACTION_REQUIRED_VOICE_ERRORS | frozenset(
    {
        "upstream_http_404",
        "upstream_http_429",
        "bridge_request_failed",
    }
)

KNOWN_VOICE_ERRORS: frozenset[str] = BRIDGE_SAFE_VOICE_ERRORS | frozenset(
    {
        "connection_failed",
        "connection_lost",
        "voice_check_failed",
        "response_stalled",
    }
)


def is_action_required_error(error: object) -> bool:
    """Return True when ``error`` signals a user-actionable login/account failure."""
    return isinstance(error, str) and error in ACTION_REQUIRED_VOICE_ERRORS


def is_known_voice_error(error: object) -> bool:
    """Return True when ``error`` is a registered fixed-enum voice error code."""
    if not isinstance(error, str):
        return False
    return error in KNOWN_VOICE_ERRORS or (
        error.startswith("startup_failed:") and len(error) > len("startup_failed:")
    )
