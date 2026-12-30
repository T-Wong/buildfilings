"""Minimal public-only settings stub for zero-secret GitHub Actions weekly refresh."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PublicSettings:
    admin_email: str = "wongtyler1@gmail.com"
    cta_url: str = ""
    indexnow_key: str = ""
    price_label: str = "$99/mo"


def get_settings() -> PublicSettings:
    return PublicSettings()
