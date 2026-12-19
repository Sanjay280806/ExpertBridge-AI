"""Create the secret files for the production setup (slice 6.12).

    python scripts/prod_secrets.py

Writes random values into ./secrets, one file per secret, readable only by you where the system
allows it. Existing files are never overwritten, so running it again is safe. The values are not
printed. Keep the folder out of Git (it is in .gitignore) and include it in your own backups.
"""

import os
import secrets
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "secrets"


def _write(name: str, value: str) -> bool:
    path = FOLDER / name
    if path.exists():
        return False
    path.write_text(value + "\n" if value else "", encoding="utf-8")
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:  # Windows keeps its own permissions
        pass
    return True


def main() -> int:
    FOLDER.mkdir(exist_ok=True)
    existing = FOLDER / "postgres_password"
    # Letters and numbers only, so the password is safe inside the database address.
    password = (
        existing.read_text(encoding="utf-8").strip()
        if existing.exists()
        else secrets.token_hex(24)
    )
    values = {
        "secret_key": secrets.token_urlsafe(48),
        "postgres_password": password,
        "database_url": f"postgresql+psycopg://expertbridge:{password}@postgres:5432/expertbridge",
        "minio_user": "expertbridge",
        "minio_password": secrets.token_hex(24),
        "local_llm_api_key": "",
        "gemini_api_key": "",
        "smtp_password": "",
    }
    for name, value in values.items():
        created = _write(name, value)
        print(f"{'created' if created else 'kept   '} secrets/{name}")
    print("Done. Put a model server key, Gemini key or mail password into its file if you need one.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
