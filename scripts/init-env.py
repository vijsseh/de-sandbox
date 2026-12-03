"""Generate missing local secrets without replacing existing credentials."""
import base64
import os
from pathlib import Path
import re
import secrets


def main():
    path = Path(__file__).resolve().parents[1] / ".env"
    content = path.read_text() if path.exists() else ""
    defaults = {
        "AIRFLOW_DB_PASSWORD": secrets.token_hex(24),
        "AIRFLOW_ADMIN_USERNAME": "admin",
        "AIRFLOW_ADMIN_PASSWORD": secrets.token_hex(24),
        "AIRFLOW_ADMIN_EMAIL": "admin@example.com",
        "AIRFLOW_FERNET_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(),
        "AIRFLOW_WEBSERVER_SECRET_KEY": secrets.token_hex(32),
    }
    for key, value in defaults.items():
        match = re.search(rf"^{key}=(.*)$", content, re.MULTILINE)
        if match and match.group(1).strip() not in ("", "''", '""'):
            continue
        if match:
            content = content[:match.start()] + f"{key}={value}" + content[match.end():]
        else:
            content = content.rstrip("\n") + f"\n{key}={value}\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(content)
    print(".env configured (existing values preserved; secrets not printed).")


if __name__ == "__main__":
    main()
