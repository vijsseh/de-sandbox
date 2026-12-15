# 07. Spark Structured Streaming в Jupyter

**После главы:** сможете читать поток, парсить сообщения и управлять короткими запусками. Миссия 07.

## От DataFrame к streaming DataFrame

Structured Streaming представляет поток как пополняемую таблицу. В micro-batch режиме Spark периодически выбирает новые диапазоны source offsets, строит батч, выполняет преобразования и пишет результат. Trigger задаёт способ запуска, но не гарантирует завершение батча за заданное время. Если обработка занимает больше интервала, растёт backlog.

```mermaid
flowchart LR
    K[Streaming source] --> B[Micro-batch N]
    B --> T[Transformations]
    T --> S[Sink]
    C[Checkpoint] -.- B
    C -.- S
```

| Batch | Streaming |
|---|---|
| `spark.read` | `spark.readStream` |
| `df.write` | `df.writeStream` |
| конечный набор | потенциально бесконечный набор |
| `show()` как action | streaming query с sink |

Для подключения нужны согласованные версии Spark, Scala, kafka connector, spark-avro и Hadoop S3A (если используете s3a). Не копируйте Maven-координаты от другой версии. S3A endpoint, path-style и авторизацию настройте по окружению, не записывайте секреты в ноутбук.

## Безопасный первый эксперимент без Kafka

Выполните в Jupyter с готовой SparkSession. Источник rate генерирует учебные строки, ничего не пишет в общий Kafka.

```python
from pyspark.sql import functions as F
stream = spark.readStream.format('rate').option('rowsPerSecond', 5).load()
selected = stream.filter(F.col('value') % 2 == 0)
q = (selected.writeStream.format('console')
     .outputMode('append').trigger(processingTime='5 seconds').start())
try:
    q.awaitTermination(25)
finally:
    q.stop()
```

Измените trigger, сравните micro-batches и `q.recentProgress`. В Jupyter console sink может писать в логи driver, а не в ячейку. Для просмотра маленького demo можно использовать memory sink с уникальным queryName; не используйте его для production или тестов восстановления. Пример rate не гарантирует фиксированное количество записей: смотрите фактические показатели.

## Kafka source и парсинг

Kafka source предоставляет binary `key`, `value`, topic, partition, offset, timestamp, timestampType (headers по настройке). `startingOffsets` действует для нового streaming query, восстановление определяется checkpoint. Spark Kafka source управляет позициями через собственный checkpoint, а не стандартным commit offsets consumer group. Не используйте общую group.id для конкурирующих запросов.

В JSON из `value.cast('string')` извлеките структуру с явным `StructType` через `from_json`. Проверьте malformed JSON, отсутствующие поля и неверные типы на fixtures. В permissive mode не полагайтесь только на `struct IS NULL`: проверьте поведение corrupt-record поля и содержимого struct; сохраните raw bytes/строку и coordinates.

В нашем Avro Confluent необходимо проверить header, извлечь schema ID, выбрать writer schema, удалить первые 5 байт и передать payload в `from_avro`. Упрощённый фрагмент для заранее проверенного одного ID и полученной схемы:

```python
from pyspark.sql.avro.functions import from_avro
# valid_header_df: только сообщения с проверенными magic byte и schema ID
payload = F.expr('substring(value, 6, length(value) - 5)')
decoded = from_avro(payload, writer_schema_json, {'mode': 'PERMISSIVE'})
```

Непроверенные headers, неизвестные схемы и ошибки — отдельный маршрут в quarantine. В стандартном Apache Spark `from_avro` принимает JSON-строку схемы, не выполняет автоматически lookup по Registry. Для нескольких версий используйте writer schema каждой версии, приводя к общей reader schema; не делайте HTTP-запрос на каждую строку. ClickHouse AvroConfluent скрывает эту техническую работу.

## Запись результатов

| Sink | Учебное назначение |
|---|---|
| Console/memory | Небольшие отладочные потоки |
| Parquet | Bronze/Silver и результаты экспериментов в S3 |
| foreachBatch | Вызов пакетной записи (например JDBC в ClickHouse) |

У каждого независимого query свой checkpoint. Для JDBC через foreachBatch повтор одного batch возможен, обеспечьте идемпотентность; аргумент batchId полезен внутри одной истории query, но после нового checkpoint нумерация может начаться заново. При отдельных Bronze, Silver и quarantine queries фиксируйте одинаковые границы данных и учитывайте независимый прогресс.

`processingTime='5 seconds'` подходит для короткого online эксперимента. `availableNow=True` обрабатывает доступный на старте backlog и завершает query; это не гарантирует закрытие последних event-time окон. Не вызывайте `processAllAvailable()` на бесконечном активном потоке как способ гарантированно быстро остановиться.

## Практика

- [ ] Запустить rate source на 25–60 секунд, остановить query и разобрать progress.
- [ ] Проверить JSON-парсер на маленькой batch-выборке, не записывая в общий поток.
- [ ] Получить Avro writer schema и проверить десериализацию одного тестового payload.
- [ ] Спроектировать отдельные sink paths и checkpoints; описать route ошибок.
- [ ] Перенести механизмы в миссию 07 и показать схему/offsets сохранённого Bronze.

**Самопроверка:** почему `show()` нельзя вызвать на обычном streaming DataFrame? Почему 1s trigger не гарантирует latency 1s? Что означает availableNow? Почему парсинг нужно тестировать до постоянной записи?

Документация: [Spark 3.5.8 Kafka integration](https://spark.apache.org/docs/3.5.8/structured-streaming-kafka-integration.html), [Structured Streaming](https://spark.apache.org/docs/3.5.8/structured-streaming-programming-guide.html), [Avro](https://spark.apache.org/docs/3.5.8/sql-data-sources-avro.html).
