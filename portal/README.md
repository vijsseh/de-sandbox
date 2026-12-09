# Student Portal

MVP-портал для приглашений студентов, ссылок на сервисы и загрузки DAG.

## Запуск backend

```bash
cd portal/backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Переменные окружения описаны в `.env.example`. В MVP используется SQLite; для
развёртывания следует указать PostgreSQL через `DATABASE_URL`.

## Безопасность

Приглашение содержит одноразовый токен, в базе хранится только его SHA-256-хеш.
Пароли не отправляются через Kafka. Kafka используется для учебных событий:
`student.registered`, `dag.uploaded`, `dag.validated`.

## Jupyter внутри workspace

В конфигурации JupyterHub задан CSP `frame-ancestors` для
`https://dataengineerlab.online` и собственного origin. Политика применяется и к
страницам Hub, и к JupyterLab через аргументы запуска пользовательских серверов.
При смене домена портала обновите разрешённый origin в
`jupyterhub/jupyterhub_config.py` и тестах `tests/test_jupyter_embedding.py`.

После развёртывания перезапустите уже работающие пользовательские серверы через
JupyterHub (Stop My Server → Start My Server), предварительно сохранив ноутбуки:
новые аргументы применяются только при запуске. Перезапуск прерывает ядра и задачи.
Вход в JupyterHub по-прежнему отдельный от входа в портал; iframe не добавляет SSO.

Проверка конфигурации: `python3 -m unittest discover -s tests -v` из корня проекта.
