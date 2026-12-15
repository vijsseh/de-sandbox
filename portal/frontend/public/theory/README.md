# Streaming Data Engineering — теория и тренажёр

Подготовительный курс к `streaming_lab_assignment_v3.md`. Уровень Junior+ / Middle: предполагается базовое знание SQL, Python и DataFrame. Не нужно предварительно знать Kafka, ClickHouse Streaming или Spark Structured Streaming.

## Как учиться

1. Прочитайте главу перед соответствующей миссией лабораторной.
2. Разберите пример на датчиках (это отдельный учебный домен, не решение интернет-магазина).
3. Предскажите результат мини-эксперимента, затем проверьте его на своих тестовых таблицах или в Jupyter.
4. Ответьте на вопросы самопроверки без подсказок. Если застряли, вернитесь к указанной концепции или документации.
5. Перенесите идею в основной проект и сохраните свои измерения.

В примерах нет готовых DDL рабочих таблиц, полного DAG, или готового ETL интернет-магазина. Преподаватель предоставляет постоянно работающие Kafka, Schema Registry и Producer v2. Студент самостоятельно строит платформу. Spark работает ограниченными сессиями в Jupyter, Airflow использует только SQL/Python без Spark jobs.

## Карта курса

| Глава | Миссия | Практический результат |
|---|---|---|
| [01. Kafka, JSON, Avro](01-kafka-avro.md) | 01 | Чтение сообщений и понимание offsets |
| [02. ClickHouse Streaming ETL](02-clickhouse-streaming.md) | 02 | Kafka Engine и Materialized Views |
| [03. Data Quality](03-data-quality.md) | 03 | Правила, карантин, мониторинг |
| [04. SQL и бизнес-витрины](04-business-marts.md) | 04 | JOIN без размножения и метрики |
| [05. Физическое хранение и сжатие](05-clickhouse-storage.md) | 05 | Engine, типы, ключи и бенчмарк |
| [06. Airflow, S3 и Parquet](06-airflow-s3.md) | 06 | Идемпотентный бэкап и восстановление |
| [07. Spark Structured Streaming](07-spark-streaming.md) | 07 | Source, parser, sink, micro-batches |
| [08. Stateful Processing](08-stateful-processing.md) | 08 | Watermark, State Store, окна, JOIN |
| [09. Checkpoint и Recovery](09-checkpoint-recovery.md) | 09 | Restart, replay и безопасная очистка |
| [10. Сверка и производительность](10-reconciliation-latency.md) | 10 | Offset reconciliation, latency, throughput |

## Перед запуском

- [ ] Получить адреса и доступы Kafka/Registry, уточнить retention и сетевые настройки.
- [ ] Зафиксировать версии Spark (3.5+), ClickHouse, Airflow и совместимых библиотек Kafka, Avro, S3A.
- [ ] Выделить свои имена БД, consumer groups и каталоги S3; примеры запускать только в личной песочнице.
- [ ] Использовать UTC и Unix milliseconds для сопоставления времени. Не хранить секреты в Git.

Кодовые фрагменты иллюстрируют отдельные механизмы, а не являются готовым развёртываемым стендом. Конкретные сетевые адреса, версии, зависимости и результаты нагрузочных экспериментов зависят от окружения.
