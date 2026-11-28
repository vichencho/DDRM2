#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

if [ -e .env ]; then
  printf '.env already exists; refusing to overwrite it.\n' >&2
  exit 1
fi

python3 - <<'PY'
from pathlib import Path
from secrets import token_hex

content = "\n".join(
    [
        "APP_ENV=development",
        "SITE_ADDRESS=http://localhost",
        "POSTGRES_DB=drm_store",
        "POSTGRES_USER=drm_app",
        f"POSTGRES_PASSWORD={token_hex(32)}",
        f"SESSION_SECRET={token_hex(32)}",
        "WHATSAPP_PHONE=",
        "STORE_CURRENCY=USD",
        "",
    ]
)
path = Path(".env")
with path.open("x", encoding="utf-8") as env_file:
    env_file.write(content)
path.chmod(0o600)
print("Created .env with private random development secrets.")
PY
