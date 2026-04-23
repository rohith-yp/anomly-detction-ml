from __future__ import annotations

from flask import request
from flask_socketio import emit

from backend.api.logging_context import log_extra
from backend.api.security import verify_auth_token


def register_socket_events(socketio, logger) -> None:
    @socketio.on("connect")
    def handle_connect(auth=None):
        token = None
        if isinstance(auth, dict):
            token = auth.get("token")
        token = token or request.args.get("token")
        payload = verify_auth_token(token)
        if not payload:
            return False
        logger.info("socket_connected sid=%s", request.sid, extra=log_extra(user_id=payload.get("id")))
        emit("connected", {"message": "WebSocket connection established"})

    @socketio.on("disconnect")
    def handle_disconnect():
        logger.info("socket_disconnected sid=%s", request.sid, extra=log_extra())
