# Data Engineering Sandbox

Учебный стенд: JupyterHub с отдельным контейнером на студента, PySpark,
Kafka с генератором заказов и Airflow 2.10.5 с LocalExecutor и PostgreSQL.
Spark работает в режиме `local[2]` внутри студенческого контейнера, а не
в Standalone-кластере. Dockerfile `images/spark` оставлен для будущего кластера.

## Запуск

Нужны Docker Engine, Docker Compose v2 и Python 3.

```bash
python3 scripts/init-env.py
docker compose --profile images build
docker compose up -d
docker compose ps
```

Скрипт создаёт недостающие настройки Airflow в `.env` с правами `0600`.
При повторном запуске сохраняет существующие значения. Пароль администратора
находится в `AIRFLOW_ADMIN_PASSWORD`; имя по умолчанию — `admin`.
Секреты не коммитить. Для S3 дополните `.env` настройками из `.env.example`;
само наличие этих переменных ещё не настраивает доступ из Spark.

Интерфейсы доступны на localhost:

- JupyterHub: http://127.0.0.1:8088 — регистрация с подтверждением администратором.
- Kafka UI: http://127.0.0.1:8089.
- Airflow: http://127.0.0.1:8090.

`student-image` — сервис только для сборки в профиле `images`.
Запускайте обычный `up` без этого профиля: студенческие контейнеры создаёт Hub.
После изменения студенческого образа пересоберите его и перезапустите сервер
студента через Hub.

## Уроки и DAG-и

Уроки включены в студенческий образ в `/opt/lessons`. В терминале JupyterLab
скопируйте их в постоянную рабочую директорию (существующие файлы сохранятся):

```bash
cp -rn /opt/lessons /home/jovyan/work/
```

Работы студентов сохраняются в отдельных Docker volumes. DAG-и Airflow
размещайте в `airflow/dags`, плагины — в `airflow/plugins`.
Airflow запускает Python-задачи; интеграции Spark/S3 требуют отдельной настройки
провайдеров и Connections. Deferrable operators потребуют triggerer.

## Обновление и диагностика

```bash
python3 scripts/init-env.py
docker compose config --quiet
docker compose --profile images build
docker compose up -d
docker compose logs --tail=100 airflow-init airflow-scheduler airflow-webserver
```

Init выполняет миграции и создаёт администратора, только если его ещё нет.
Изменение `.env` не меняет пароль уже существующего пользователя Airflow
или роли PostgreSQL. Их смена выполняется отдельно, с синхронизацией `.env`.
Значения с `$` в `.env` заключайте в одинарные кавычки, чтобы Compose
не интерпретировал их как подстановку переменных.

Не меняйте Fernet key при обычном обновлении: он нужен для расшифровки
сохранённых Connections и Variables. Общий webserver secret нужен scheduler
и webserver для доступа к логам. При добавлении Fernet key к старой установке
ранее записанные незашифрованные значения нужно пересохранить через Airflow.

## Сохранение и восстановление

Сохраняйте `.env`, каталог DAG-ов, дамп PostgreSQL (`pg_dump -U airflow airflow`
в контейнере `airflow-db`), `hub_data`, `airflow_logs` и пользовательские volumes
`de-sandbox-user-*`. Для согласованной копии файловых volumes остановите
пишущие в них сервисы и студенческие контейнеры. Kafka хранится в `kafka_data`.

При восстановлении сначала верните `.env` с прежним Fernet key, затем
восстановите volumes и PostgreSQL из дампа на совместимой версии; после этого
запускайте Airflow. `docker compose down` сохраняет volumes; опция `-v` удаляет
данные Compose и не подходит для обычного обновления.

Ansible рассчитан на Ubuntu и генерирует отсутствующие секреты перед запуском.
Внешний Nginx завершает TLS и передаёт схему во внутренний прокси. Его порт
8088 должен оставаться доступным только на loopback доверенного хоста.

## Развёртывание через Ansible

Из каталога `ansible` скопируйте `inventory.ini.example` в `inventory.ini`,
укажите адрес сервера, SSH-пользователя с sudo и настоящий `letsencrypt_email`.
Общие настройки находятся в `group_vars/de_servers.yml`: домен, путь установки,
репозиторий, ветка, пользователь деплоя и таймаут готовности.
Перед выпуском сертификата DNS домена должен указывать на сервер, а порты
80 и 443 быть доступны извне. SSH-ключ хоста должен быть известен контроллеру.

```bash
cd ansible
ansible-playbook site.yml     # bootstrap → proxy → deploy: первый запуск
ansible-playbook deploy.yml   # последующие обновления приложения
ansible-playbook proxy.yml    # изменение конфигурации HTTPS
ansible-playbook bootstrap.yml # изменение подготовки сервера
```

При необходимости добавьте `--ask-become-pass`. Bootstrap создаёт пользователя
деплоя, но SSH-ключ для его входа настраивается отдельно.
Playbook deploy обновляет установленный скрипт и его настройки, затем вызывает
`/usr/local/sbin/de-sandbox-deploy`. Тот же скрипт пользователь деплоя может
запускать через `sudo` без аргументов. Он клонирует репозиторий при первом
запуске, обновляет выбранную ветку fast-forward, собирает образы, ждёт готовности
Compose и проверяет JupyterHub, Kafka UI и состояние БД/scheduler Airflow.
Приложение берётся из Git: локальные незакоммиченные изменения не попадут на сервер.

Nginx перечитывает настройки через handlers только после изменений и успешного
`nginx -t`. Изменение домена не удаляет автоматически конфигурацию старого сайта.
