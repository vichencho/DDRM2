from dataclasses import dataclass
import os
import re
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    database_url: str
    session_secret: str
    app_env: str = "development"
    store_name: str = "DISTRIBUIDORA DRM"
    store_currency: str = "USD"
    whatsapp_phone: str = ""
    media_root: str = "/var/lib/distribuidora-drm/media"

    @property
    def secure_cookies(self) -> bool:
        return self.app_env == "production"

    @classmethod
    def from_environment(cls) -> "Settings":
        database_url = os.environ.get("DATABASE_URL", "")
        session_secret = os.environ.get("SESSION_SECRET", "")
        app_env = os.environ.get("APP_ENV", "development")
        whatsapp_phone = os.environ.get("WHATSAPP_PHONE", "")
        currency = os.environ.get("STORE_CURRENCY", "USD").upper()
        media_root = os.environ.get(
            "MEDIA_ROOT", "/var/lib/distribuidora-drm/media"
        )

        if not database_url:
            raise ValueError("Debes configurar la variable DATABASE_URL.")
        if len(session_secret.encode("utf-8")) < 32:
            raise ValueError("SESSION_SECRET debe tener al menos 32 bytes.")
        if app_env not in {"development", "production", "test"}:
            raise ValueError("APP_ENV debe ser development, production o test.")
        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("STORE_CURRENCY debe ser un código ISO de tres letras.")
        if whatsapp_phone and not re.fullmatch(r"[0-9]{7,15}", whatsapp_phone):
            raise ValueError("WHATSAPP_PHONE debe contener entre 7 y 15 dígitos.")

        return cls(
            database_url=database_url,
            session_secret=session_secret,
            app_env=app_env,
            store_currency=currency,
            whatsapp_phone=whatsapp_phone,
            media_root=media_root,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_environment()
