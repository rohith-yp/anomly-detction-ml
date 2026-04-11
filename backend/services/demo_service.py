import uuid
from datetime import datetime
from backend.db.engine import get_sessionmaker
from backend.db.models import DemoRequest

def get_demo_requests():
    """Load all demo requests from DB."""
    Session = get_sessionmaker()
    with Session() as session:
        requests = session.query(DemoRequest).order_by(DemoRequest.created_at.desc()).all()
        return [r.to_dict() for r in requests]

def save_demo_request(data):
    """Save a new demo request."""
    Session = get_sessionmaker()
    with Session() as session:
        try:
            new_request = DemoRequest(
                id=str(uuid.uuid4()),
                full_name=data.get("fullName", ""),
                email=data.get("email", ""),
                phone=data.get("phone", ""),
                organization=data.get("organization", ""),
                role=data.get("role", ""),
                cameras=data.get("cameras", ""),
                message=data.get("message", ""),
                status="pending",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            session.add(new_request)
            session.commit()
            return new_request.to_dict()
        except Exception as e:
            print(f"[DEMO SERVICE ERROR] Failed to save request: {e}")
            session.rollback()
            return None

def update_demo_request_status(request_id, status, scheduled_for=None):
    """Update the status of a request."""
    Session = get_sessionmaker()
    with Session() as session:
        try:
            req = session.query(DemoRequest).filter(DemoRequest.id == request_id).first()
            if req:
                req.status = status
                if scheduled_for:
                    # Remove the Z from ISO string to parse in python <= 3.10 if needed
                    parsed_date = datetime.fromisoformat(scheduled_for.replace('Z', '+00:00'))
                    req.scheduled_for = parsed_date
                session.commit()
                return True
            return False
        except Exception as e:
            print(f"[DEMO SERVICE ERROR] Failed to update request: {e}")
            session.rollback()
            return False

def delete_demo_request(request_id):
    """Delete a request entirely."""
    Session = get_sessionmaker()
    with Session() as session:
        try:
            req = session.query(DemoRequest).filter(DemoRequest.id == request_id).first()
            if req:
                session.delete(req)
                session.commit()
                return True
            return False
        except Exception as e:
            print(f"[DEMO SERVICE ERROR] Failed to delete request: {e}")
            session.rollback()
            return False
