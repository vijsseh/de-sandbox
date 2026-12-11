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
