# Доступ к Kafka

Kafka использует `SASL_PLAINTEXT` и ACL. Пароли задаются только в серверном `.env`.

## Пользователи

- `admin` — администрирование Kafka;
- `student-readonly` — просмотр и чтение топиков `orders` и `student-events`;
- `producer` — запись в `orders`;
- `portal` — запись событий в `student-events`.

Kafka UI использует отдельный HTTP-login из `KAFKA_UI_USERNAME`/`KAFKA_UI_PASSWORD` и подключается к Kafka как `student-readonly`. Поэтому операции записи в UI должны завершаться отказом ACL.

## Проверка

После запуска Compose:

```bash
sudo docker compose ps kafka kafka-acl-init kafka-ui
sudo docker compose logs kafka-acl-init
```

Проверять чтение и запись следует Kafka CLI с SASL properties-файлом. Пароли не указываются в Git и не вставляются в команды shell.

Изменение listener/auth-настроек требует планового перезапуска Kafka. Перед первым включением SASL нужно сделать резервную копию `kafka_data`.
