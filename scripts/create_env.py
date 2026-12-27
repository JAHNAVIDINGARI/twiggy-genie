"""Create .env in the project root with random local secrets.

Run from the project root: python scripts/create_env.py
It never changes an existing .env file.
"""

import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build_env(template: str, password: str) -> str:
    url = f"postgresql+asyncpg://twiggy:{password}@127.0.0.1:15432/twiggy"
    for name, value in {
        "POSTGRES_PASSWORD": password,
        "DATABASE_URL": url,
        "AUTH_TOKEN_SECRET": secrets.token_urlsafe(48),
        "TEST_DATABASE_URL": url,
        "ADMIN_KEY": secrets.token_urlsafe(32),
    }.items():
        if f"\n{name}=\n" not in template:
            raise ValueError(f"{name}= is missing from .env.example")
        template = template.replace(f"\n{name}=\n", f"\n{name}={value}\n")
    return template


def main() -> int:
    template = (ROOT / ".env.example").read_text(encoding="utf-8")
    try:
        # Mode "x" fails if the file exists.
        with (ROOT / ".env").open("x", encoding="utf-8", newline="\n") as file:
            file.write(build_env(template, secrets.token_hex(24)))
    except FileExistsError:
        print(".env already exists, so it was not changed.")
        return 1
    print("Created .env with random local secrets.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
