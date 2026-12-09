# Единый вход через Keycloak

Issuer: `https://auth.dataengineerlab.online/realms/lab`.
Включение выполняется отдельно от обычного deploy: по умолчанию сохраняется прежний вход.

## Новый сервер

Для установки с нуля используйте полный `ansible/site.yml`: он создаёт окружение,
HTTPS, Keycloak и начальные аккаунты автоматически. Команда и предварительные
условия описаны в `ansible/README.md`. Начальные пароли и состояние bootstrap
хранятся на сервере в `/root/de-sandbox-keycloak/accounts.json` (0600).

Ниже — отдельный сценарий ручного перехода для уже работающего стенда; при полном
Ansible-развёртывании запускать его дополнительно не нужно.

## Подготовка и включение на сервере

1. Направить DNS `auth.dataengineerlab.online` на сервер; открыть 80/443.
2. Развернуть эту версию репозитория в `/opt/de-sandbox` обычным deploy.
3. Выполнить `sudo bash /opt/de-sandbox/keycloak/setup-server.sh prepare`.
   Скрипт сохраняет копию `.env.pre-oidc`, резервные копии PostgreSQL в
   `/root/de-sandbox-oidc-backup`, генерирует отсутствующие секреты в `.env`,
   получает отдельный TLS-сертификат и запускает Keycloak с PostgreSQL.
   Дождаться успешного ответа discovery URL issuer + `/.well-known/openid-configuration`.
4. Открыть `https://auth.dataengineerlab.online/admin/`. Начальные имя и пароль
   администратора находятся на сервере в защищённом `/opt/de-sandbox/.env`
   (`KEYCLOAK_ADMIN_USERNAME`, `KEYCLOAK_ADMIN_PASSWORD`). Не отправлять `.env` в чат/Git.
   Создать постоянного администратора realm/master, проверить вход и удалить
   временного bootstrap-администратора. Настроить MFA для постоянного администратора.
5. В realm **lab** создать новые аккаунты студентов: имя из 3–32 строчных латинских
   букв/цифр, первая буква; заполнить email, имя и фамилию, установить временный
   пароль, добавить группу **students**. Использовать новые, ранее не занятые имена.
   Имена `admin`, `administrator`, `root`, `airflow`, `jupyterhub`, `portal`, `keycloak`
   зарезервированы. Группа **lab-admins** даёт администрирование Hub, Airflow и Kafka UI;
   обычным студентам её не назначать. Она не даёт прав администратора Keycloak.
6. Выполнить `sudo bash /opt/de-sandbox/keycloak/setup-server.sh activate`.
7. В приватном окне войти в портал, сменить временный пароль; проверить открытие
   JupyterLab, Airflow и Kafka UI без повторного ввода пароля. Проверить отказ
   пользователю без группы students и невозможность получить административные права.

В режиме OIDC старые формы паролей/приглашений портала и provisioning NativeAuthenticator
отключены. Учётные записи создаёт администратор в Keycloak. Старые БД и notebook volumes
не удаляются. Автоматического присоединения старого пользователя по совпадению имени нет:
портал связывает `(issuer, sub)` с локальным профилем. Смена имени требует миграции.
**Не удаляйте и не создавайте заново Keycloak-аккаунт под старым именем:** JupyterHub и
Airflow используют имя как локальный идентификатор. Для нового человека нужно новое имя.

## Что проверять

- Portal: authorization code + PKCE, state и nonce; проверка подписи, issuer, audience
  и срока ID token через Authlib. Токены не передаются frontend. Локальная сессия — 1 час.
- JupyterHub: GenericOAuthenticator, PKCE, HTTPS userinfo, группа students;
  существующее имя admin не даёт административных прав в OIDC-режиме.
- Airflow: FAB OAuth, отдельная роль student_<username>, права на собственные DAG
  выдаёт портал. Нужна сохранённая служебная учётная запись Airflow для basic-auth API;
  её секрет не передаётся студентам и находится только в backend портала.
- Kafka UI: OIDC и RBAC; students получают чтение, lab-admins — управление.
  Это не аутентификация и ACL самого Kafka-брокера.
- CSP разрешает встраивание страниц realm/Hub только в портал и собственный origin.
  Вход в портал начинается в верхнем окне, iframe не используется для первичного входа.

Выход из портала удаляет его локальную сессию и открывает завершение сессии Keycloak.
Keycloak может запросить подтверждение. **Это не гарантирует немедленный выход из
уже открытых JupyterHub/Airflow/Kafka UI:** их локальные сессии независимы, back-channel
logout пока не реализован. Блокировка пользователя также не отзывает мгновенно все
локальные сессии; для немедленного отзыва завершить их в соответствующих приложениях.

## Обслуживание и откат

- Realm импортируется только при первом запуске. Изменения JSON и секретов в `.env`
  не обновляют автоматически уже существующие clients: обновлять через Admin API/UI.
- Резервировать PostgreSQL Keycloak (`keycloak_db_data`) и защищённый `.env`.
- Откат авторизации: вернуть `OIDC_ENABLED=false`, `KAFKA_UI_AUTH_TYPE=LOGIN_FORM`,
  `KAFKA_UI_OIDC_CONFIG=optional:file:/etc/kafbat/disabled.yml` и прежние provisioning
  flags из `.env.pre-oidc`; пересоздать приложения. Новые OIDC-профили не имеют
  локальных паролей, поэтому откат предназначен для прежних учётных записей.
- Изоляция исполнения DAG и проверка ownership остаются отдельными задачами.

## Проверки разработки

```
python3 -m unittest discover -s tests -v
PYTHONPATH=portal/backend pytest -q portal/backend/tests
npm --prefix portal/frontend run build
docker compose config --quiet
```
