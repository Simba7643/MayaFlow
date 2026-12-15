"""Administrative commands. No hardcoded production credentials."""

import argparse
import getpass
import os
import sys
from email import policy
from email.parser import BytesParser
from pathlib import Path
from sqlalchemy import select
from pydantic import TypeAdapter, EmailStr
from .database import SessionLocal
from .models import User, Permission
from .models_commercial import seed_plans
from .deps import ALL_PERMISSIONS
from .security import hash_password, audit
from .config import settings


def bootstrap():
    with SessionLocal() as db:
        seed_plans(db)
        for permission in ALL_PERMISSIONS:
            if not db.get(Permission, permission):
                db.add(Permission(id=permission, description=permission.replace(".", " ")))
        db.commit()
    print(
        "Default subscription plans and permission catalog are initialized. Existing settings were preserved."
    )


def create_admin(email, name):
    email = str(TypeAdapter(EmailStr).validate_python(email)).lower()
    password = os.environ.get("INITIAL_ADMIN_PASSWORD") or getpass.getpass(
        "New administrator password (12+ characters): "
    )
    if len(password) < 12 or len(password) > 128:
        raise ValueError("Password must contain 12–128 characters.")
    if not os.environ.get("INITIAL_ADMIN_PASSWORD") and password != getpass.getpass(
        "Confirm password: "
    ):
        raise ValueError("Passwords did not match.")
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == email)):
            raise ValueError(
                "An account already uses this email. This command never silently promotes or overwrites accounts."
            )
        user = User(
            email=email,
            name=name.strip(),
            password_hash=hash_password(password),
            email_verified=True,
            is_platform_admin=True,
            account_type="individual",
        )
        db.add(user)
        db.flush()
        audit(db, user.id, "platform_admin.created_via_cli")
        db.commit()
    print(
        "Administrator created. Sign in through /login, then open /admin. No tenant content access was granted."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("bootstrap", help="Seed configurable plan and permission metadata only.")
    sub.add_parser(
        "seed-demo",
        help="Create clearly labeled development organizations and accounts; opt-in required.",
    )
    admin = sub.add_parser(
        "create-admin", help="Create an initial secure platform administrator interactively."
    )
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", default="Platform administrator")
    mail = sub.add_parser(
        "dev-mail", help="Read the latest locally delivered email for a development account."
    )
    mail.add_argument("--email", required=True)
    args = parser.parse_args()
    try:
        if args.command == "bootstrap":
            bootstrap()
        elif args.command == "create-admin":
            create_admin(args.email, args.name)
        elif args.command == "dev-mail":
            if settings.production:
                raise ValueError("Development mail inspection is disabled in production.")
            recipient = str(TypeAdapter(EmailStr).validate_python(args.email)).lower()
            files = sorted(
                Path(settings.dev_outbox_dir).glob("*.eml"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            for path in files:
                message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
                if str(message.get("To", "")).lower() == recipient:
                    print("Subject: " + str(message.get("Subject", "")))
                    print(message.get_body(preferencelist=("plain",)).get_content())
                    break
            else:
                print(
                    "No locally delivered email found. Start the worker or run python -m app.worker --once."
                )
        else:
            from .seed import seed_demo

            result = seed_demo(os.environ.get("DEMO_PASSWORD"))
            if not result["created"]:
                print(result["message"])
            else:
                print("DEVELOPMENT SAMPLE ACCOUNTS — NEVER USE IN PRODUCTION")
                for role, email in result["accounts"].items():
                    print(f"  {role:10} {email}")
                print("Generated development password: " + result["password"])
                print(
                    "Two fictional organizations created. Store this password locally; it will not be printed again."
                )
    except (ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
