proverka
1
2
3

## Airflow Connection для S3

После миграции БД `airflow-init` создаёт Connection `selectel_s3` типа Amazon
Web Services. Он отображается в Airflow UI и доступен через
`S3Hook(aws_conn_id="selectel_s3")`. Amazon provider включён в образ Airflow.

Для первого создания задайте `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_ENDPOINT`,
`S3_REGION` и `S3_PATH_STYLE` в `.env`. Пустые ключи останавливают init с ошибкой.
Существующий Connection сохраняется без изменений; ротация ключей выполняется
через UI или отдельное обновление записи, а не изменением `.env`.
Не задавайте `AIRFLOW_CONN_SELECTEL_S3`, если хотите использовать запись из БД.

После обновления кода:

```bash
docker compose build airflow-init
docker compose run --rm airflow-init
docker compose up -d airflow-webserver airflow-scheduler
```

Init сохраняет ключ в БД с использованием Fernet-ключа Airflow. Этот Connection
общий для DAG данного экземпляра Airflow; Kafka Connection не создаётся.

## ClickHouse

ClickHouse 25.8 доступен внутри Docker как `clickhouse:8123` (HTTP), без
публикации портов на хост. Данные хранятся в volume `clickhouse_data`.
Укажите новый случайный `CLICKHOUSE_PASSWORD` в `.env`; имя общего пользователя
задаётся через `CLICKHOUSE_USER` (по умолчанию `lab`).

Базы называются `student_<username>`. Они создаются при регистрации в портале,
а для существующих пользователей портала — сервисом `clickhouse-init`.
Перед запуском Jupyter база также создаётся идемпотентно: это покрывает аккаунты,
созданные напрямую в Hub. При недоступном ClickHouse регистрация/запуск сервера
завершаются ошибкой, которую можно повторить после восстановления сервиса.

Общий аккаунт имеет доступ ко всем базам студентов. Это разделение имён, а не
изоляция доступа; отдельные credentials и роли пока не реализованы.
Удаление аккаунта студента автоматически не удаляет его базу.

Применение после обновления кода и `.env`:

```bash
docker compose up -d clickhouse portal-db
docker compose build hub portal-backend airflow-init
docker compose run --rm clickhouse-init
docker compose run --rm airflow-init
docker compose up -d hub portal-backend airflow-webserver airflow-scheduler
```

Существующие студенческие серверы нужно остановить и запустить снова, чтобы
они получили новые переменные окружения. В Jupyter:

```python
import os
import requests

response = requests.post(
    f"http://{os.environ['CLICKHOUSE_HOST']}:{os.environ['CLICKHOUSE_PORT']}/",
    auth=(os.environ['CLICKHOUSE_USER'], os.environ['CLICKHOUSE_PASSWORD']),
    params={'database': os.environ['CLICKHOUSE_DATABASE']},
    data='SELECT currentDatabase(), version() FORMAT JSON',
    timeout=30,
)
response.raise_for_status()
print(response.json())
```

В Airflow init создаёт общий Connection `clickhouse_default` типа HTTP в БД,
видимый в UI. Существующую запись не перезаписывает. Пример внутри Python-задачи:

```python
import requests
from airflow.hooks.base import BaseHook

connection = BaseHook.get_connection('clickhouse_default')
response = requests.post(
    f'{connection.host}:{connection.port}/',
    auth=(connection.login, connection.password),
    params={'database': 'student_alice'},  # заменить на свой логин
    data='SELECT currentDatabase(), version()',
    timeout=30,
)
response.raise_for_status()
print(response.text)
```

После изменения общего пароля обновите также Connection в Airflow UI;
init намеренно сохраняет существующие настройки.

## Автоостановка серверов Jupyter

Hub запускает `jupyterhub-idle-culler`: после 3600 секунд простоя по данным
JupyterHub сервер останавливается; после 10800 секунд с момента запуска —
останавливается независимо от активности, включая Spark streaming и серверы
администраторов. Проверка выполняется каждые 60 секунд, поэтому остановка
не происходит точно на границе таймаута; возможна задержка проверки и остановки.

Контейнер удаляется, файлы в `/home/jovyan/work` остаются в пользовательском
volume. Несохранённые данные ядра и файлы вне постоянных volumes теряются.
Пользователь может запустить сервер снова — отсчёт начнётся заново.

После обновления кода применить на сервере:

```bash
docker compose up -d --build --no-deps hub
```

Это пересобирает Hub с idle-culler. Его сообщения доступны через
`docker compose logs hub`. Для уже работающих серверов учитывается их
существующее время запуска: сервер старше трёх часов может быть остановлен
сразу после включения службы.
