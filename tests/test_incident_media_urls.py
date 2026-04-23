from pathlib import Path

from backend.db.models import _media_public_url


def test_media_public_url_maps_absolute_project_paths_to_api_media_urls():
    repo_root = Path(__file__).resolve().parents[1]
    absolute_video = repo_root / "backend" / "data" / "retraining" / "true_positives" / "sample.mp4"

    public_url = _media_public_url(str(absolute_video))

    assert public_url == "/api/media/backend/data/retraining/true_positives/sample.mp4"


def test_media_public_url_keeps_relative_media_paths_stable():
    assert _media_public_url("incidents/INC-1/clip.mp4") == "/api/media/incidents/INC-1/clip.mp4"
