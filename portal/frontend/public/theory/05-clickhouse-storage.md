# 05. ClickHouse: движки, типы данных, ключи и сжатие

**После главы:** сможете выбрать физическую модель по результатам эксперимента, а не по названию движка. Миссия 05.

## Как устроено хранение

ClickHouse — колоночная СУБД. При SELECT нескольких колонок не обязательно читать все остальные. В семействе MergeTree вставки создают неизменяемые parts; фоновые merges объединяют их. Внутри part данные упорядочены по ORDER BY. Разреженный индекс помогает пропускать гранулы, а не искать каждую строку по уникальному ключу.

```mermaid
flowchart LR
    A[INSERT block 1] --> P1[Part 1: sorted columns]
    B[INSERT block 2] --> P2[Part 2: sorted columns]
    P1 --> M[Background merge]
    P2 --> M
    M --> P3[Larger sorted part]
```

Слишком мелкие INSERT создают множество parts. Группировка вставок ускоряет ingestion, но увеличивает ожидание очередного блока. ORDER BY влияет одновременно на чтение и сжатие. PARTITION BY задаёт крупные группы данных для управления жизненным циклом: merges обычно не объединяют разные partitions. Не партиционируйте по высококардинальному ID без доказанной необходимости. TTL управляет сроком хранения, но его выполнение не мгновенно.

## Сравнение движков

| Engine | Что делает при merges | Что проверить |
|---|---|---|
| MergeTree | Объединяет parts, сохраняет строки | Повторный INSERT и сохранение истории |
| ReplacingMergeTree | Может оставить одну версию на одинаковый ORDER BY | Версию, FINAL, чтение до merge, границы partitions |
| SummingMergeTree | Суммирует выбранные числовые колонки для одинакового ключа | Повторную вставку, необходимость GROUP BY при чтении |
| AggregatingMergeTree | Объединяет агрегатные состояния | Пары функций State/Merge и уникальность доставки |

ORDER BY не UNIQUE constraint. ReplacingMergeTree не выполняет немедленный upsert при INSERT. Версия должна позволять однозначно выбрать нужную запись; без неё семантика зависит от порядка вставки/parts. FINAL применяет логику движка при чтении, не является бесплатным и не означает физического удаления истории. Суммирующие движки не исправляют повторные вставки сами по себе.

### Микроэксперимент

Создайте две личные таблицы с одинаковой схемой, но разными engine:

```sql
CREATE TABLE demo_versions_a
(id UInt64, version UInt64, value Int32)
ENGINE = MergeTree ORDER BY id;
CREATE TABLE demo_versions_b
(id UInt64, version UInt64, value Int32)
ENGINE = ReplacingMergeTree(version) ORDER BY id;
```

Вставьте в обе `(1,1,20),(2,1,30)` и отдельным блоком `(1,2,25),(2,1,30)`. Предскажите результат обычного SELECT и SELECT FINAL; проверьте до и после фонового merge. Не запускайте OPTIMIZE на общих таблицах. Если merge успел выполниться, отметьте это в отчёте. Затем объясните, как изменится результат, если включить version в ORDER BY.

## Типы данных

| Характер данных | Что исследовать |
|---|---|
| Целые ID | Диапазон Int/UInt; signed на входе до DQ |
| Время | DateTime против DateTime64(3, 'UTC') |
| Деньги | Целые минимальные единицы, Decimal; не Float для точных сумм |
| Повторяющиеся строки | String, LowCardinality(String), Enum |
| Пропуски | Nullable; стоимость null-map, семантика default |

Для ID заказа в лабораторной нужен диапазон signed long на входе. Не используйте UInt8 для quantity до проверки отрицательных/некорректных значений. Типы Silver выбирают после валидации. Enum удобен для закрытого набора, но неизвестный статус важно сохранить как ошибку, а не потерять при парсинге. LowCardinality — словарный тип, не codec.

## Как работает сжатие

LZ4 и ZSTD — универсальные lossless кодеки. LZ4 обычно быстрый, ZSTD часто даёт более плотное сжатие, но стоимость зависит от уровня и данных. Delta кодирует разности соседних целых значений, DoubleDelta — разности разностей; T64 полезен для некоторых целочисленных последовательностей с малым эффективным диапазоном. Эффект зависит от сортировки, распределения и типа колонки.

Пример синтаксиса на датчиках (не готовый DDL проекта):

```sql
reading_ts DateTime64(3, 'UTC') CODEC(Delta, ZSTD(1)),
room LowCardinality(String) CODEC(ZSTD(1)),
measurement Float64 CODEC(LZ4)
```

Если timestamps: 1000, 1005, 1010, 1015, то соседние дельты одинаковы. Попробуйте выписать Delta и DoubleDelta для ряда 1000, 1001, 1004, 1010. Как изменится результат при перемешивании?

## Честный бенчмарк

1. Зафиксируйте одинаковый набор строк, например 100 000+, объём вставок и одинаковые запросы.
2. Сравните codecs при неизменных engine, типах, ORDER BY и PARTITION BY. Ключи и типы исследуйте в отдельном эксперименте.
3. Измерьте после сопоставимого состояния parts/merges. Зафиксируйте ресурсы и прогрев кеша. Сделайте несколько повторов.
4. Проверьте DQ: количество, уникальность и значения совпадают, если сравниваете таблицы одинаковой семантики.

Диагностический запрос (имя своей demo-таблицы подставить):

```sql
SELECT sum(rows) AS rows_on_disk, sum(bytes_on_disk) AS disk_bytes,
       sum(data_compressed_bytes) AS compressed_bytes,
       sum(data_uncompressed_bytes) AS uncompressed_bytes
FROM system.parts
WHERE active AND database = currentDatabase() AND table = 'demo_versions_a';
```

`system.columns` или `system.parts_columns` — показатели по колонкам. `system.query_log` — query_duration_ms, read_rows, read_bytes, memory_usage; учитывайте асинхронное заполнение лога и доступы. Компрессия ratio = uncompressed/compressed; bytes_on_disk включает накладные расходы и не равен compressed_bytes. Скорость вставки = строки / секунды. Не смешивайте storage codec с Kafka compression или Parquet codec.

| Codec | Bytes on disk | Ratio | Insert rows/s | SELECT p50 ms | SELECT p95 ms |
|---|---:|---:|---:|---:|---:|
| LZ4 | | | | | |
| ZSTD(1) | | | | | |
| ZSTD(3) | | | | | |
| Свой вариант | | | | | |

## Практика

- [ ] Сравнить два engine на одинаковых дублях и объяснить последствия для аудита.
- [ ] Проверить два ключа сортировки на поиске ID и временном диапазоне, сравнить read_rows.
- [ ] Провести бенчмарк кодеков, построить графики размера/скорости; отдельно проверить LowCardinality.
- [ ] Заполнить матрицу engine, ORDER BY, partition, TTL и типов для слоёв проекта.

**Самопроверка:** когда FINAL нужен? Почему нельзя выбирать engine только по объёму таблицы? Почему Delta может не помочь случайным ID? Как доказать, что сжатие не потеряло данные?

Документация: [MergeTree](https://clickhouse.com/docs/engines/table-engines/mergetree-family/mergetree), [ReplacingMergeTree](https://clickhouse.com/docs/engines/table-engines/mergetree-family/replacingmergetree), [Compression codecs](https://clickhouse.com/docs/sql-reference/statements/create/table#column_compression_codec), [Бенчмарк схем и кодеков](https://clickhouse.com/blog/optimize-clickhouse-codecs-compression-schema).
