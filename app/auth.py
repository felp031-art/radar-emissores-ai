"""Senha opcional por HTTP Basic, lida na subida do processo."""

from __future__ import annotations

import base64
import os
import secrets

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response


class BasicAuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, username: str, password: str) -> None:
        super().__init__(app)
        self.username = username
        self.password = password

    async def dispatch(self, request, call_next):
        if request.url.path == "/health":
            return await call_next(request)
        header = request.headers.get("authorization", "")
        if header.startswith("Basic "):
            try:
                decoded = base64.b64decode(header[6:].strip()).decode("utf-8")
                user, password = decoded.split(":", 1)
            except (ValueError, UnicodeDecodeError):
                user, password = "", ""
            user_ok = secrets.compare_digest(user, self.username)
            password_ok = secrets.compare_digest(password, self.password)
            if user_ok and password_ok:
                return await call_next(request)
        return Response(
            "Autenticação necessária.",
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="Radar de Emissores"'},
        )


def install_auth(app) -> bool:
    username = os.environ.get("RADAR_BASIC_USER", "").strip()
    password = os.environ.get("RADAR_BASIC_PASSWORD", "").strip()
    if not username or not password:
        return False
    app.add_middleware(BasicAuthMiddleware, username=username, password=password)
    return True
