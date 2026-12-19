"""Create the first administrator of a new installation (slice 6.12).

Production refuses the demo accounts, so a fresh system needs one real admin, who then invites
everyone else in the app:

    docker compose -f docker-compose.prod.yml run --rm migrate \\
        python -m app.create_admin --email admin@example.org --name "Ada Admin"

The password is asked for twice, or read from the file named by --password-file. It is never
taken from the command line, where it would stay in the shell history.
"""

import argparse
import getpass
import sys
from pathlib import Path

from sqlalchemy import func, select

from app.core.db import session_scope
from app.core.security import hash_password
from app.models import Role, User, UserRole
from app.services import audit

MIN_PASSWORD = 12


def _password(path: str | None) -> str | None:
    if path:
        return Path(path).read_text(encoding="utf-8").strip()
    first = getpass.getpass("Password (at least 12 characters): ")
    if first != getpass.getpass("The same password again: "):
        print("The passwords do not match.", file=sys.stderr)
        return None
    return first


def create(email: str, name: str, password: str, *, allow_more: bool = False) -> int:
    email = email.strip().lower()
    if len(password) < MIN_PASSWORD:
        print(f"The password needs at least {MIN_PASSWORD} characters.", file=sys.stderr)
        return 1
    with session_scope() as db:
        admin_role = db.scalar(select(Role).where(Role.name == "admin"))
        if admin_role is None:
            print("The roles are missing. Run the migrations first.", file=sys.stderr)
            return 1
        admins = db.scalar(
            select(func.count()).select_from(UserRole).where(UserRole.role_id == admin_role.id)
        )
        if admins and not allow_more:
            print(
                "An administrator exists already. Use --another to add one more.", file=sys.stderr
            )
            return 1
        if db.scalar(select(User.id).where(func.lower(User.email) == email)):
            print("Another account already uses this email.", file=sys.stderr)
            return 1
        user = User(
            name=name.strip(),
            email=email,
            password_hash=hash_password(password),
            onboarding_completed=True,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=admin_role.id, assigned_by=None))
        audit.record(db, "user.created_by_command", "user", user.id, None, role="admin")
        db.commit()
    print(f"Administrator {email} created. Sign in and invite the others under People.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Creates an administrator account.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--password-file", help="read the password from this file")
    parser.add_argument("--another", action="store_true", help="add one even if an admin exists")
    args = parser.parse_args(argv)
    password = _password(args.password_file)
    if password is None:
        return 1
    return create(args.email, args.name, password, allow_more=args.another)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
