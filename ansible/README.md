# Развёртывание стенда

Запускайте команды из каталога `ansible/`. Подготовьте `inventory.ini`
по образцу `inventory.ini.example` с адресом сервера и SSH-пользователем.
Для задач требуется доступ к sudo на сервере.

Полная настройка сервера:

```bash
ansible-playbook site.yml -e letsencrypt_email=you@example.com
```

`site.yml` выполняет плейбуки в следующем порядке:

1. `docker.yml` — системные зависимости и Docker.
2. `application.yml` — загрузка репозитория, сборка студенческого образа и запуск сервисов.
3. `https.yml` — Nginx, сертификат Let's Encrypt и HTTPS.
4. `deploy-access.yml` — скрипт обновления и разрешение sudo для `de-admin`.

Каждый плейбук можно запускать отдельно, например после установки Docker:

```bash
ansible-playbook application.yml
```

Для `https.yml` домен `dataengineerlab.online` должен указывать на сервер,
а HTTP-порт должен быть доступен для проверки Let's Encrypt.
При получении сертификата передайте `letsencrypt_email` через `-e`
или задайте его в переменных inventory. Для `deploy-access.yml` пользователь
`de-admin` должен уже существовать на сервере.

`deploy.yml` сохранён как совместимая точка входа и импортирует `site.yml`.
GitHub Actions по-прежнему обновляет приложение через скрипт
`/usr/local/sbin/de-sandbox-deploy`.

Проверка синтаксиса без подключения к серверу:

```bash
ansible-playbook -i inventory.ini.example site.yml --syntax-check
```
