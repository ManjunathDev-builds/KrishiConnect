"""Management CLI for KrishiConnect (e.g., secure Owner account bootstrap)."""
import argparse
import getpass
import sys

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.audit import AuditLog
from app.models.user import AccountStatus, User, UserRole


def create_owner(email: str, name: str, password: str, phone: str | None = None) -> int:
    db = SessionLocal()
    try:
        normalized_email = email.lower().strip()
        existing = db.query(User).filter(User.email == normalized_email).first()
        if existing:
            print(f"Owner or user with email '{normalized_email}' already exists (role={existing.role}).")
            return 1

        owner = User(
            full_name=name.strip(),
            email=normalized_email,
            phone=phone.strip() if phone else None,
            password_hash=hash_password(password),
            role=UserRole.OWNER.value,
            status=AccountStatus.ACTIVE.value,
            preferred_language="en",
            state="Karnataka",
            is_verified=True,
        )
        db.add(owner)
        db.flush()
        db.add(
            AuditLog(
                actor_id=owner.id,
                action="system.owner_bootstrapped",
                target_type="user",
                target_id=owner.id,
                details=f"Owner account created via CLI for {normalized_email}",
            )
        )
        db.commit()
        print(f"Platform Owner created successfully: {owner.email} (id={owner.id})")
        return 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    owner_cmd = sub.add_parser("create-owner", help="Create a Platform Owner (Super Admin) account")
    owner_cmd.add_argument("--email", required=True)
    owner_cmd.add_argument("--name", required=True)
    owner_cmd.add_argument("--phone", required=False, default=None)
    owner_cmd.add_argument("--password", required=False, default=None)

    args = parser.parse_args(argv)
    if args.command == "create-owner":
        password = args.password or getpass.getpass("Owner password (min 8 chars): ")
        if len(password) < 8:
            print("Error: Password must be at least 8 characters.", file=sys.stderr)
            return 1
        return create_owner(args.email, args.name, password, args.phone)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
