# 10. Offset Reconciliation, Latency и сравнение архитектур

**После главы:** сможете доказать согласованность трёх копий данных, найти пропуски и сравнить задержки корректным экспериментом. Миссия 10.

## Сверять нужно фиксированный диапазон

Kafka непрерывно пополняется. ClickHouse работает постоянно, Spark — несколько минут. Сравнение полных таблиц по count приведёт к ложным расхождениям. Зафиксируйте для каждой пары topic/partition стартовую позицию L и конечную U (exclusive). Сравнивайте сообщения из [L,U) после того, как обе стороны обработали диапазон. Учитывайте earliest available и retention. Для полной сверки получите фактический список читаемых coordinates из Kafka диагностическим bounded consumer: последовательность offsets не обязана быть плотной.

```mermaid
flowchart TD
    K[Kafka: frozen per-partition range] --> A[ClickHouse Bronze]
    K --> B[Spark Bronze in S3]
    A --> C[Airflow Backup in S3]
    A --> R[Reconciliation]
    B --> R
    C --> R
    K -. reference set .-> R
```

Сначала сверяйте Bronze, включая ошибки парсинга, до Watermark и business dedup. Потом сравнивайте DQ-статусы по coordinates, Silver по бизнес-ключам и Gold по одинаковому grain и закрытым окнам.

## Мультимножества вместо count/min/max

| Offset одной партиции | Source A count | Source B count |
|---:|---:|---:|
| 10 | 1 | 1 |
| 11 | 1 | 0 |
| 12 | 0 | 1 |
| 13 | 2 | 1 |
| 14 | 1 | 2 |

У источников одинаковое общее число строк и min/max, но есть пропуски и отличия кратности. Предскажите результаты для каждого offset. Затем сделайте маленькие DataFrame с этими значениями и сравните через `groupBy(key).count()` и full outer JOIN; при отсутствии строки замените только отсутствующий счётчик на ноль. SQL-паттерн: объединить два набора с меткой source через UNION ALL, сгруппировать по coordinates, вычислить отдельные `countIf`. Missing и duplicate — независимые флаги, иначе можно скрыть одно нарушение другим.

Одинаковые множества offsets не означают одинаковый payload. Для углублённой сверки сравнивайте канонизированные бизнес-поля, схемы, NULL и типы, не включайте разные processed_at в равенство payload. Если оба пайплайна пропустили один offset, их взаимное сравнение не найдёт потерю: нужен эталон Kafka. Не сравнивайте S3 backup с текущей изменившейся таблицей вместо исходного backup snapshot. Для Spark Parquet используйте чтение с учётом журнала file sink `_spark_metadata`; простой glob может включить неподтверждённые файлы.

## Как измерять задержку

| Метка | Смысл |
|---|---|
| `event_ts_ms` | Бизнес-время |
| `sent_at_ms` | Передача сообщения Producer |
| `kafka_timestamp` | Время записи из Kafka (CreateTime/LogAppendTime) |
| `processed_at` | Время вычисления выражения в обработчике |
| `first_visible_at` | Первый успешный SELECT, увидевший запись |

`send delay = sent_at_ms - event_ts_ms`; `processing latency ≈ processed_at_ms - sent_at_ms`; `visibility latency ≈ first_visible_at_ms - sent_at_ms`. `now64()`/`current_timestamp()` не фиксируют точный момент успешной записи на диск. Время первого наблюдения — верхняя оценка времени доступности в пределах измерения, с погрешностью polling и длительности запроса. Для измерения доступности используйте один наблюдатель, UTC и синхронизированные часы; фиксируйте время до/после SELECT и интервал опроса. Для битого payload Producer v2 сохраняет sent_at и experiment_id в Kafka headers.

```mermaid
sequenceDiagram
    participant P as Producer
    participant K as Kafka
    participant C as ClickHouse native
    participant S as Spark micro-batch
    participant O as Observer
    P->>K: sent_at
    K->>C: Consume
    K->>S: Consume
    C->>C: Insert
    O->>C: SELECT sample coordinates
    S->>S: Insert to same target type
    O->>S: SELECT sample coordinates
```

В схеме Spark и ClickHouse записывают в отдельные таблицы одного ClickHouse. Наблюдатель опрашивает эти таблицы по одному и тому же фиксированному подмножеству coordinates. В реальном эксперименте порядок видимости может быть любым. Запись Spark в S3 — отдельный тест: другой sink означает другие условия. Сравнивайте одинаковую глубину преобразований и DQ, одинаковые условия сети и нагрузки. Не включайте ожидаемую задержку закрытия окон в latency сырого ingestion; измеряйте latency Gold отдельно.

## Перцентили и throughput

P50 — медиана, P95 — значение, относительно которого примерно 95% наблюдений не больше, P99 показывает хвост распределения. Используйте один способ вычисления percentile для обоих контуров и достаточный размер выборки. Среднее может скрыть медленные записи. Throughput = фактически обработанные записи / длительность наблюдения. Lag показывает backlog, а не то же самое, что latency. Отдельно считайте непрочитанные/неувиденные к дедлайну сообщения, не исключайте их молча из оценки.

```python
# latencies_ms — ваши наблюдения; demo статистики, не измерение проекта
import numpy as np
latencies_ms = [100, 120, 130, 150, 300, 800, 2000]
print(np.percentile(latencies_ms, [50, 95, 99]))
```

## План исследовательского эксперимента

Поток преподавателя не меняется по запросу студента: сравнивайте три Spark trigger (1, 5, 10 s) на фиксированных временных участках близкой нагрузки; для повторяемости фиксируйте offsets, входную скорость и конфигурацию. Не подменяйте преподавательский Producer. Если нагрузка отличается, отметьте ограничение; отдельный контролируемый тест можно делать только на собственном локальном источнике. Для ClickHouse исследуйте разрешённые настройки потребителей и flush, каждый раз меняя один параметр. Прогрев и catch-up от backlog исследуйте отдельно от steady state.

| Run | Pipeline | Config | N expected/seen | p50 ms | p95 ms | p99 ms | rows/s | Missing/duplicates |
|---|---|---|---|---:|---:|---:|---:|---|
| 1 | ClickHouse | | | | | | | |
| 1 | Spark | trigger=1s | | | | | | |
| 2 | Spark | trigger=5s | | | | | | |
| 3 | Spark | trigger=10s | | | | | | |

## Streaming vs Batch

Сравнивайте только закрытые окна, единые DQ и правила дедупликации, одинаковые business metrics и фактический диапазон данных. Batch может включить валидные поздние записи, исключённые stateful операцией. Это ожидаемая разница, но её нужно подтвердить конкретными событиями и progress. Отдельно объясните незакрытые окна, duplicates, incomplete ranges и JOIN time range. Нельзя считать всё расхождение watermark loss автоматически.

## Практика и защита

- [ ] Сверить три Bronze копии по coordinates и кратности, сверить с Kafka на ограниченной выборке.
- [ ] Сравнить DQ-классификацию и бизнес-поля для общих offsets.
- [ ] Измерить ingestion и visibility latency двух контуров; построить распределения и P50/P95/P99.
- [ ] Построить графики throughput, backlog и объяснить ограничения измерения.
- [ ] Сопоставить закрытые окна Spark и batch-эталон; перечислить конкретные причины diff.
- [ ] Сформулировать, при каких требованиях выбрали бы ClickHouse Kafka Engine, а при каких Spark Stateful Processing.

**Самопроверка:** зачем сравнивать кратность? Почему p95 может выглядеть лучше, если игнорировать потерянные записи? Что доказывает manifest? Почему нельзя сравнивать Spark в режиме catch-up с ClickHouse steady state? Как убедиться, что late event не потерялось в Bronze?

Документация: [Spark Kafka source](https://spark.apache.org/docs/3.5.8/structured-streaming-kafka-integration.html), [Kafka Engine](https://clickhouse.com/docs/engines/table-engines/integrations/kafka), [S3](https://clickhouse.com/docs/sql-reference/table-functions/s3).
