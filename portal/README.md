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
