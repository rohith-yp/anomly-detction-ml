from __future__ import annotations

import argparse
import os
import sys

from backend.runtime_profiles import resolve_runtime_mode, valid_runtime_modes
from backend.services.demo_seed_service import sync_default_access_users
from backend.services.user_account_service import ensure_admin_user, get_user_inventory


def _apply_mode(mode: str | None) -> str:
    if mode:
        os.environ["VIGIL_MODE"] = mode
    return resolve_runtime_mode(default="customer_local")


def _print_inventory(mode: str) -> int:
    inventory = get_user_inventory()
    print(f"Runtime mode: {mode}")
    print(f"Total users: {inventory['total_users']}")
    print(f"Admin users: {inventory['admin_users']}")
    print(f"Active admin users: {inventory['active_admin_users']}")
    return 0


def _ensure_admin(args: argparse.Namespace, mode: str) -> int:
    user, created, updated = ensure_admin_user(
        email=args.email,
        password=args.password,
        name=args.name,
        phone=args.phone,
        runtime_mode=mode,
        update_password=bool(args.update_password),
    )

    if created:
        action = "created"
    elif updated:
        action = "updated"
    else:
        action = "verified"

    print(f"Admin user {action}.")
    print(f"Email: {user.email}")
    print(f"Role: {user.role}")
    print(f"Status: {user.status}")
    return 0


def _sync_defaults(mode: str) -> int:
    result = sync_default_access_users()
    print(f"Runtime mode: {mode}")
    print("Default local pilot users synchronized.")
    print(f"Created: {result['created']}")
    print(f"Updated: {result['updated']}")
    print(f"Removed legacy users: {result['removed']}")
    print(f"Migrated references: {result['migrated_references']}")
    print("Active emails:")
    for email in result["emails"]:
        print(f"- {email}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect or bootstrap customer-facing admin users for VIGIL.")
    parser.add_argument(
        "--mode",
        choices=list(valid_runtime_modes()),
        help="Override VIGIL_MODE before running the command.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("status", help="Show total users and admin-user counts in the configured database.")

    ensure_parser = subparsers.add_parser("ensure", help="Create or update an admin user.")
    ensure_parser.add_argument("--email", required=True, help="Admin login email.")
    ensure_parser.add_argument("--password", required=True, help="Admin password.")
    ensure_parser.add_argument("--name", required=True, help="Admin display name.")
    ensure_parser.add_argument("--phone", default="", help="Optional admin phone number.")
    ensure_parser.add_argument(
        "--update-password",
        action="store_true",
        help="Replace the password hash when the user already exists.",
    )
    subparsers.add_parser(
        "sync-defaults",
        help="Install the supported local pilot users and remove legacy starter accounts.",
    )

    args = parser.parse_args()
    mode = _apply_mode(args.mode)

    try:
        if args.command == "status":
            return _print_inventory(mode)
        if args.command == "ensure":
            return _ensure_admin(args, mode)
        if args.command == "sync-defaults":
            return _sync_defaults(mode)
    except (RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
