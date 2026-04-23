from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class RuntimeProfile:
    name: str
    demo_mode: bool
    demo_features_enabled: bool
    demo_auth_enabled: bool
    seed_demo_users: bool
    allow_self_register: bool
    protect_demo_booking_create: bool
    offline_mode_default: bool
    online_mode_locked: bool
    simulator_enabled: bool
    requires_persistent_auth_secret: bool


RUNTIME_PROFILES: dict[str, RuntimeProfile] = {
    "demo_local": RuntimeProfile(
        name="demo_local",
        demo_mode=True,
        demo_features_enabled=True,
        demo_auth_enabled=True,
        seed_demo_users=True,
        allow_self_register=True,
        protect_demo_booking_create=False,
        offline_mode_default=False,
        online_mode_locked=False,
        simulator_enabled=True,
        requires_persistent_auth_secret=False,
    ),
    "customer_local": RuntimeProfile(
        name="customer_local",
        demo_mode=False,
        demo_features_enabled=False,
        demo_auth_enabled=False,
        seed_demo_users=False,
        allow_self_register=False,
        protect_demo_booking_create=True,
        offline_mode_default=False,
        online_mode_locked=False,
        simulator_enabled=False,
        requires_persistent_auth_secret=True,
    ),
    "pi_lite": RuntimeProfile(
        name="pi_lite",
        demo_mode=False,
        demo_features_enabled=False,
        demo_auth_enabled=False,
        seed_demo_users=False,
        allow_self_register=False,
        protect_demo_booking_create=True,
        offline_mode_default=False,
        online_mode_locked=False,
        simulator_enabled=False,
        requires_persistent_auth_secret=True,
    ),
}


def valid_runtime_modes() -> tuple[str, ...]:
    return tuple(RUNTIME_PROFILES.keys())


def resolve_runtime_mode(default: str = "customer_local") -> str:
    raw = (os.getenv("VIGIL_MODE") or "").strip().lower()
    if raw in RUNTIME_PROFILES:
        return raw

    if raw:
        return default

    if (os.getenv("DEMO_MODE") or "").strip().lower() in {"1", "true", "yes", "on"}:
        return "demo_local"

    return default


def resolve_runtime_profile(default: str = "customer_local") -> RuntimeProfile:
    return RUNTIME_PROFILES[resolve_runtime_mode(default=default)]
