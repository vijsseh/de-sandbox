# 02. ClickHouse: Kafka Engine и Materialized Views

**После главы:** поймёте, как ClickHouse самостоятельно читает Kafka и записывает события в постоянные таблицы. Миссия 02.

## Три разных роли таблиц

Kafka Engine — интерфейс к потоку, а не долговременное хранилище. Постоянная таблица семейства MergeTree хранит данные на диске. Incremental Materialized View действует как обработчик новых вставляемых блоков: выполняет SELECT над блоком и записывает результат в целевую таблицу.

```mermaid
flowchart LR
    K[Kafka] --> E[Kafka Engine]
    R[Registry] -. schema .-> E
    E --> M[Incremental MV]
    M --> B[Persistent table]
    B --> Q[SELECT for analysis]
```

Когда к Kafka Engine подключено MV, ClickHouse может фоново получать блоки сообщений, обрабатывать их и сохранять результаты. Размер блока, число consumers и тайминги flush влияют на задержку и нагрузку. Прямой SELECT из рабочей Kafka Engine таблицы не используйте как обычный просмотр данных: можно вмешаться в чтение; анализируйте постоянный слой.

## Форматы и настройки

| Настройка | Смысл |
|---|---|
| `kafka_broker_list` | Адреса брокеров |
| `kafka_topic_list` | Топики |
| `kafka_group_name` | Consumer group, уникальная для студента и независимого чтения |
| `kafka_format` | Например, JSONEachRow или AvroConfluent |
| `format_avro_schema_registry_url` | URL Registry для AvroConfluent |
| `kafka_num_consumers` | Число consumers на таблицу |
| `kafka_flush_interval_ms` | Настройка интервала сброса блока (проверьте версию) |

Registry должен быть доступен из самого ClickHouse. При встрече нового schema ID ClickHouse получает схему и кеширует её. Kafka bootstrap — лишь первый адрес: advertised listeners брокеров также должны быть достижимы.

## Мини-пример: MV без Kafka

Выполните в своей базе, заменив имена при необходимости. Этот маленький пример показывает семантику MV, а не архитектуру лабораторной.

```sql
CREATE TABLE demo_sensor_raw (sensor String, temp Int32)
ENGINE = MergeTree ORDER BY sensor;
CREATE TABLE demo_sensor_positive (sensor String, temp Int32)
ENGINE = MergeTree ORDER BY sensor;
CREATE MATERIALIZED VIEW demo_sensor_mv TO demo_sensor_positive AS
SELECT sensor, temp FROM demo_sensor_raw WHERE temp >= 0;
INSERT INTO demo_sensor_raw VALUES ('a',21),('b',-5),('c',19);
SELECT * FROM demo_sensor_positive ORDER BY sensor;
```

До запуска предскажите результат. Затем вставьте ещё одну строку. Измените старую строку в source (только в demo) и проверьте, будет ли MV автоматически пересчитывать исторические данные. Инкрементальная MV не является постоянно пересчитываемым SQL-запросом: она реагирует на новые вставки в источник, а не на все UPDATE/DELETE/merge или обновления правой стороны JOIN.

## Метаданные и ошибки

В Kafka Engine доступны виртуальные поля `_topic`, `_partition`, `_offset`, `_timestamp`, в поддерживаемых версиях `_timestamp_ms`, `_headers.name` и `_headers.value`. Переносите нужные поля в постоянный слой. Уточните режимы ошибок на своей версии. `kafka_handle_error_mode='stream'` предоставляет `_error` и `_raw_message` для ошибок парсинга; для корректных сообщений `_raw_message` не гарантирует оригинальный payload. Если нужен весь raw, проектируйте отдельное чтение. Не скрывайте ошибки настройкой пропуска битых записей.

При повторной доставке один offset может записаться ещё раз: Kafka Engine и внешний sink не образуют универсальную транзакцию exactly-once. Аудит должен сохранить кратность физических доставок.

## Если данные не идут

```mermaid
flowchart TD
    A[Bronze пустая] --> B[Сеть и advertised listeners]
    B --> C[Consumer group и offsets]
    C --> D[Формат и Registry]
    D --> E[MV прикреплена и цель существует]
    E --> F[system.kafka_consumers и логи]
```

Начните с доступности брокеров из контейнера, проверьте целевые таблицы и журнал ошибок. Не удаляйте чужие группы и не читайте общий топик с чужой группой.

## Практика

- [ ] Разобрать demo MV и объяснить, почему оно не является полноценным ETL с DQ.
- [ ] Нарисовать собственный путь сообщения от Kafka до Bronze с полями аудита.
- [ ] Составить таблицу настроек Kafka Engine для JSON и Avro без готового DDL проекта.
- [ ] Записать план диагностики битого сообщения: откуда получить raw error и координаты.

**Самопроверка:** что хранит Kafka Engine? Почему необходимо постоянное хранилище? Что произойдёт с повторной вставкой блока? Почему MV с JOIN не обязана реагировать на вставку в правую таблицу?

Документация: [Kafka Engine](https://clickhouse.com/docs/engines/table-engines/integrations/kafka), [AvroConfluent](https://clickhouse.com/docs/interfaces/formats/AvroConfluent), [Incremental MV](https://clickhouse.com/docs/materialized-view/incremental-materialized-view).
