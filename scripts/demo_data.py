from __future__ import annotations

import argparse
import os
from pathlib import Path

from backend.runtime_profiles import resolve_runtime_mode, valid_runtime_modes
from backend.services.demo_seed_service import ensure_demo_users, reset_demo_state

REPO_ROOT = Path(__file__).resolve().parents[1]


def _apply_mode(mode: str | None) -> str:
    if mode:
        os.environ["VIGIL_MODE"] = mode
    return resolve_runtime_mode(default="customer_local")


def _require_demo_mode(*, mode: str, force: bool) -> None:
    if mode == "demo_local" or force:
        return
    raise RuntimeError(
        "Demo data commands are only supported for VIGIL_MODE=demo_local. "
        "Pass --force only when you intentionally want to override that guard."
    )


def seed_demo(mode: str, *, force: bool) -> int:
    _require_demo_mode(mode=mode, force=force)
    result = ensure_demo_users()
    print("Demo users ensured.")
    print(f"Created: {result['created']}")
    print(f"Updated: {result['updated']}")
    print(f"Accounts: {', '.join(result['emails'])}")
    return 0


def reset_demo(
    mode: str,
    *,
    include_media: bool,
    include_reports: bool,
    force: bool,
) -> int:
    _require_demo_mode(mode=mode, force=force)
    result = reset_demo_state(
        project_root=REPO_ROOT,
        include_media=include_media,
        include_reports=include_reports,
    )
    print("Demo state reset complete.")
    print(f"Reports cleared: {'yes' if include_reports else 'no'}")
    print(f"Media cleared: {'yes' if include_media else 'no'}")
    print(f"Seeded users: {', '.join(result['users_seeded']['emails'])}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed or reset supported demo_local data for VIGIL.")
    parser.add_argument(
        "--mode",
        choices=list(valid_runtime_modes()),
        help="Override VIGIL_MODE before running the command.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Override the demo_local guard. Use carefully.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("seed", help="Ensure the supported demo users exist.")

    reset_parser = subparsers.add_parser("reset", help="Reset incidents/demo data and reseed supported demo users.")
    reset_parser.add_argument(
        "--include-media",
        action="store_true",
        help="Also clear backend/media/live, backend/media/uploads, and backend/media/incidents.",
    )
    reset_parser.add_argument(
        "--include-reports",
        action="store_true",
        help="Also clear generated files under backend/reports.",
    )

    args = parser.parse_args()
    mode = _apply_mode(args.mode)

    if args.command == "seed":
        return seed_demo(mode, force=bool(args.force))
    if args.command == "reset":
        return reset_demo(
            mode,
            include_media=bool(args.include_media),
            include_reports=bool(args.include_reports),
            force=bool(args.force),
        )

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
