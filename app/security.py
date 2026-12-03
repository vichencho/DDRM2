import hashlib
import hmac
import secrets
from urllib.parse import quote

from fastapi import HTTPException, Request, status
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.models import AdminUser

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    if len(password) < 14:
        raise ValueError("La contraseña debe tener al menos 14 caracteres.")
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def issue_tracking_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return token, digest


def tracking_token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def verify_csrf(request: Request, token: str) -> None:
    expected = request.session.get("csrf_token")
    if not isinstance(expected, str) or not hmac.compare_digest(expected, token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El token del formulario no es válido. Recarga la página e inténtalo de nuevo.",
        )


def current_admin(request: Request, db: Session) -> AdminUser:
    admin_id = request.session.get("admin_id")
    if not isinstance(admin_id, int):
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/admin/login"},
        )
    admin = db.get(AdminUser, admin_id)
    if admin is None:
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/admin/login"},
        )
    return admin


def whatsapp_link(phone: str, message: str) -> str | None:
    if not phone:
        return None
    return f"https://wa.me/{phone}?text={quote(message, safe='')}"
