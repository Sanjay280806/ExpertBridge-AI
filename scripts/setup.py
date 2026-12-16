"""Creates .env from .env.example, with a random SECRET_KEY. An existing .env is never changed."""

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "replace-with-a-long-random-secret"


def main() -> None:
    target = ROOT / ".env"
    if target.exists():
        print(".env already exists, so it was left unchanged.")
        return
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    target.write_text(
        text.replace(PLACEHOLDER, secrets.token_urlsafe(48)), encoding="utf-8", newline="\n"
    )
    print("Created .env with a new SECRET_KEY.")
    print("Next: add LOCAL_LLM_BASE_URL and LOCAL_LLM_MODEL to .env to turn on AI answers.")


if __name__ == "__main__":
    main()
