from sqlalchemy import select

from backend.db import IncidentAction
from pathlib import Path

from backend.db import get_session
from backend.services.demo_service import get_demo_requests
from backend.services.incident_storage import add_incident


def auth_headers(token: str):
    return {'Authorization': f'Bearer {token}'}


def test_protected_route_requires_token(client):
    response = client.get('/api/users')
    assert response.status_code == 401


def test_admin_can_access_users(client, admin_token):
    response = client.get('/api/users', headers=auth_headers(admin_token))
    assert response.status_code == 200
    payload = response.get_json()
    assert any(user['email'] == 'admin@vigil.com' for user in payload)


def test_demo_booking_status_update_accepts_scheduled_for(client, admin_token):
    create_resp = client.post('/api/demo-bookings', json={
        'fullName': 'Demo User',
        'email': 'demo@example.com',
        'phone': '123',
        'organization': 'Acme',
        'role': 'Manager',
        'cameras': '4',
        'message': 'Need a demo',
    })
    assert create_resp.status_code == 201
    booking_id = create_resp.get_json()['id']

    update_resp = client.put(
        f'/api/demo-bookings/{booking_id}/status',
        json={'status': 'scheduled', 'scheduled_for': '2026-04-20T13:45:00Z'},
        headers=auth_headers(admin_token),
    )
    assert update_resp.status_code == 200

    bookings = get_demo_requests()
    booking = next(item for item in bookings if item['id'] == booking_id)
    assert booking['status'] == 'scheduled'
    assert booking['scheduled_for'].startswith('2026-04-20T13:45:00')


def test_search_camera_filter_uses_camera_id(client, admin_token):
    add_incident('CAM-042', 'violence', 0.95, 'violence/demo.mp4', 'test-model')
    add_incident('CAM-283', 'crash', 0.91, 'crash/demo.mp4', 'test-model')

    response = client.get('/api/search?camera=CAM-042', headers=auth_headers(admin_token))
    assert response.status_code == 200
    payload = response.get_json()
    assert payload['results']
    assert any('CAM-042' in item.get('subtitle', '') for item in payload['results'])


def test_startup_without_videos_directory_keeps_health_up(client):
    response = client.get('/api/health')
    assert response.status_code == 200
    payload = response.get_json()
    assert payload['ok'] is True
    assert payload['runtime_mode'] == 'demo_local'
    assert isinstance(payload['boot_id'], str)
    assert payload['boot_id']
    assert payload['auth']['login_enabled'] is True
    assert payload['auth']['self_register_enabled'] is False


def test_process_video_returns_error_status_on_failed_inference(client, admin_token, app_module, monkeypatch, tmp_path):
    monkeypatch.setitem(app_module.app.extensions['vigil'], 'process_video', lambda camera_id, video_path: {
        'success': False,
        'error': 'inference failed',
        'event': 'error',
    })
    video_dir = tmp_path / "Videos"
    video_dir.mkdir()
    dummy_video = video_dir / 'bad.mp4'
    dummy_video.write_text('fake video content')
    monkeypatch.setattr(app_module, 'VIDEO_DIR', video_dir)
    monkeypatch.setitem(app_module.app.extensions['vigil'], 'video_dir', video_dir)
    monkeypatch.setattr(app_module.app.extensions['vigil']['camera_service'], 'video_dir', video_dir)

    response = client.post(
        '/api/process-video',
        json={'camera_id': 'CAM-042', 'video_path': 'bad.mp4'},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 500
    payload = response.get_json()
    assert payload['code'] == 'video_processing_failed'
    assert payload['error'] == 'inference failed'


def test_process_video_rejects_outside_videos_path(client, admin_token, app_module, monkeypatch, tmp_path):
    video_dir = tmp_path / "Videos"
    video_dir.mkdir()
    monkeypatch.setattr(app_module, 'VIDEO_DIR', video_dir)
    monkeypatch.setitem(app_module.app.extensions['vigil'], 'video_dir', video_dir)
    monkeypatch.setattr(app_module.app.extensions['vigil']['camera_service'], 'video_dir', video_dir)

    response = client.post(
        '/api/process-video',
        json={'camera_id': 'CAM-042', 'video_path': 'C:\\Windows\\System32\\notepad.exe'},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 400
    assert 'Invalid or missing video_path' in response.get_json().get('message', '')


def test_ack_incident_ignores_spoofed_user_id(client, admin_token):
    incident = add_incident('CAM-042', 'violence', 0.92, 'violence/demo.mp4', 'test-model')
    response = client.post(
        f"/api/incidents/{incident['id']}/ack",
        json={'user_id': 'spoofed-user'},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload['ack_by'] != 'spoofed-user'
    assert payload['ack_by'] is not None


def test_reject_feedback_records_explicit_reject_action(client, admin_token):
    incident = add_incident('CAM-042', 'violence', 0.91, 'violence/demo.mp4', 'test-model')
    response = client.post(
        f"/api/incidents/{incident['id']}/feedback",
        json={'feedback_type': 'reject'},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 200

    Session = get_session()
    with Session() as session:
        action_types = {
            row.action_type
            for row in session.scalars(
                select(IncidentAction).where(IncidentAction.incident_id == incident['id'])
            ).all()
        }

    assert {'feedback-label', 'reject'}.issubset(action_types)


def test_comment_endpoint_records_incident_comment_action(client, admin_token):
    incident = add_incident('CAM-042', 'violence', 0.9, 'violence/demo.mp4', 'test-model')
    response = client.post(
        f"/api/incidents/{incident['id']}/comment",
        json={'comment': 'Checked lobby feed and confirmed crowd cleared.'},
        headers=auth_headers(admin_token),
    )
    assert response.status_code == 200

    Session = get_session()
    with Session() as session:
        comments = [
            row.note
            for row in session.scalars(
                select(IncidentAction)
                .where(IncidentAction.incident_id == incident['id'])
                .where(IncidentAction.action_type == 'comment')
            ).all()
        ]

    assert 'Checked lobby feed and confirmed crowd cleared.' in comments
