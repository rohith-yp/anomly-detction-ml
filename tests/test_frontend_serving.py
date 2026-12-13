from __future__ import annotations

import os
from pathlib import Path

os.environ["VIGIL_MODE"] = "demo_local"
os.environ["FAST_BOOT"] = "1"
os.environ["UNIT_TEST"] = "1"

from backend.app import app


def test_flask_serves_built_spa_and_preserves_api_404(tmp_path: Path):
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>VIGIL SPA</body></html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")

    previous = app.config.get("FRONTEND_DIST_DIR")
    app.config["FRONTEND_DIST_DIR"] = str(dist_dir)
    try:
        client = app.test_client()

        root_res = client.get("/")
        assert root_res.status_code == 200
        assert b"VIGIL SPA" in root_res.data

        app_res = client.get("/app")
        assert app_res.status_code == 200
        assert b"VIGIL SPA" in app_res.data

        asset_res = client.get("/assets/app.js")
        assert asset_res.status_code == 200
        assert b"console.log('ok');" in asset_res.data

        api_res = client.get("/api/does-not-exist")
        assert api_res.status_code == 404
        assert api_res.get_json()["code"] == "not_found"

        auth_res = client.get("/auth/does-not-exist")
        assert auth_res.status_code == 404
        assert auth_res.get_json()["code"] == "not_found"
    finally:
        if previous is None:
            app.config.pop("FRONTEND_DIST_DIR", None)
        else:
            app.config["FRONTEND_DIST_DIR"] = previous
