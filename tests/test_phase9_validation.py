from __future__ import annotations

import json

from scripts.pilot_smoke import run_smoke
from scripts.soak_runner import run_soak


def test_phase9_pilot_smoke_in_process_generates_resolved_incident_and_report(tmp_path):
    output_path = tmp_path / "pilot-smoke.json"

    summary = run_smoke(
        mode="demo_local",
        output_path=output_path,
    )

    assert summary["success"] is True
    assert output_path.exists()

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert saved["success"] is True
    assert saved["incident"]["status"] == "resolved"
    assert saved["report"]["id"]
    assert "live_hls" in saved["checks"]
    assert "evidence_playback" in saved["checks"]
    assert {"detect", "feedback-label", "acknowledge", "dispatch", "comment", "resolve"}.issubset(
        set(saved["incident"]["action_types"])
    )


def test_phase9_soak_runner_short_laptop_profile_stays_healthy(tmp_path):
    output_path = tmp_path / "soak-laptop.json"

    summary = run_soak(
        profile="laptop",
        mode="demo_local",
        duration_seconds=6,
        source_count=2,
        poll_seconds=1.0,
        output_path=output_path,
    )

    assert summary["success"] is True
    assert not summary["critical_failures"]
    assert summary["max_running_sources"] >= 1
    assert summary["min_running_sources"] >= 1
    assert output_path.exists()


def test_phase9_soak_runner_short_pi_lite_profile_boots_without_demo_flags(tmp_path):
    output_path = tmp_path / "soak-pi-lite.json"

    summary = run_soak(
        profile="pi_lite",
        mode="pi_lite",
        duration_seconds=5,
        source_count=1,
        poll_seconds=1.0,
        output_path=output_path,
    )

    assert summary["success"] is True
    assert not summary["critical_failures"]
    assert summary["mode"] == "pi_lite"
    assert summary["requested_source_count"] == 1
    assert summary["final_active_streams"] >= 1
    assert output_path.exists()
