#!/usr/bin/env bash
set -euo pipefail
umask 077
# Run as root on the deployment host after this revision is installed.
# Stage 1 prepares Keycloak; stage 2 switches applications after user creation.
cd /opt/de-sandbox
case "${1:-prepare}" in
  prepare)
    python3 keycloak/configure_env.py .env
    install -d /var/www/letsencrypt /root/de-sandbox-oidc-backup
    docker compose exec -T portal-db pg_dump -U portal portal > /root/de-sandbox-oidc-backup/portal.sql
    docker compose exec -T airflow-db pg_dump -U airflow airflow > /root/de-sandbox-oidc-backup/airflow.sql
    chmod 600 /root/de-sandbox-oidc-backup/*.sql
    if [[ ! -f /etc/letsencrypt/live/auth.dataengineerlab.online/fullchain.pem ]]; then
      install -m 644 keycloak/nginx-auth-http.conf /etc/nginx/sites-available/de-keycloak
      ln -sfn /etc/nginx/sites-available/de-keycloak /etc/nginx/sites-enabled/de-keycloak
      nginx -t
      systemctl reload nginx
      certbot certonly --webroot -w /var/www/letsencrypt -d auth.dataengineerlab.online \
        --non-interactive --agree-tos --register-unsafely-without-email
    fi
    cp -n /etc/nginx/sites-available/dataengineerlab.online /root/de-sandbox-oidc-backup/nginx.conf
    python3 - <<'PYTHON'
from pathlib import Path
path = Path('/etc/nginx/sites-available/dataengineerlab.online')
source = path.read_text()
anchor = '        proxy_pass http://127.0.0.1:8089;'
addition = '\n        proxy_hide_header X-Frame-Options;\n        add_header Content-Security-Policy "frame-ancestors \'self\' https://dataengineerlab.online" always;'
if anchor + addition not in source:
    if source.count(anchor) != 1:
        raise SystemExit('Kafka UI proxy location must be reviewed before updating Nginx')
    path.write_text(source.replace(anchor, anchor + addition))
PYTHON
    install -m 644 keycloak/nginx-auth.conf /etc/nginx/sites-available/de-keycloak
    ln -sfn /etc/nginx/sites-available/de-keycloak /etc/nginx/sites-enabled/de-keycloak
    nginx -t
    systemctl reload nginx
    docker compose up -d keycloak-db keycloak
    ;;
  activate)
    curl --fail --silent --show-error https://auth.dataengineerlab.online/realms/lab/.well-known/openid-configuration >/dev/null
    python3 keycloak/configure_env.py .env --activate
    docker compose config --quiet
    docker compose up -d --build --force-recreate portal-backend portal-frontend hub airflow-webserver kafka-ui
    ;;
  *) echo 'Usage: setup-server.sh prepare|activate' >&2; exit 2 ;;
esac
