"""Generate deployment-local secrets without printing them or overwriting an existing file."""

import argparse
import os
from pathlib import Path
import re
import secrets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--domain", help="Public hostname for a unified-domain deployment")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    target = root / ".env"
    if target.exists():
        parser.error(".env already exists. Edit it explicitly; existing secrets were preserved.")
    if args.production and not args.domain:
        parser.error("--production requires --domain, for example app.your-company.com")
    if args.domain and not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?", args.domain):
        parser.error("Use a hostname without protocol, path, port or spaces.")
    template = (root / ".env.example").read_text()
    values = {
        "replace_with_random_migration_password": secrets.token_hex(24),
        "replace_with_random_application_password": secrets.token_hex(24),
        "replace_with_at_least_32_cryptographically_random_characters": secrets.token_hex(32),
    }
    for old, new in values.items():
        template = template.replace(old, new)
    if args.production:
        domain = args.domain.lower()
        overrides = {
            "ENVIRONMENT": "production",
            "COOKIE_SECURE": "true",
            "PUBLIC_HOST": domain,
            "PUBLIC_URL": "https://" + domain,
            "API_URL": "https://" + domain,
            "ALLOWED_ORIGINS": "https://" + domain,
            "TRUSTED_HOSTS": domain + ",backend,localhost,127.0.0.1",
            "SMTP_FROM": "MayaFlow <noreply@" + domain + ">",
            "VAPID_SUBJECT": "mailto:ops@" + domain,
        }
        template = (
            "\n".join(
                key + "=" + overrides[key]
                if "=" in line and (key := line.split("=", 1)[0]) in overrides
                else line
                for line in template.splitlines()
            )
            + "\n"
        )
    with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(template)
    print("Created .env with fresh application and database secrets.")
    if args.production:
        print(
            "Configure SMTP and verify domain routing before starting production; optional providers remain disabled until configured."
        )


if __name__ == "__main__":
    main()
