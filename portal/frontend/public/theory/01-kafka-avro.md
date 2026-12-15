# 01. Kafka, форматы сообщений и Schema Registry

**После главы:** сможете прочитать сообщение, объяснить его координаты, отличие JSON от Avro и найти writer schema. Подготовка к миссии 01.

## Зачем Kafka

Kafka — долговечный распределённый журнал событий. Producer пишет в топик, Consumer читает. Прочитанное сообщение не исчезает: историю ограничивают retention и настройки топика. Разные приложения могут независимо читать один поток.

```mermaid
flowchart LR
    P[Producer] --> T[Topic]
    T --> P0[Partition 0]
    T --> P1[Partition 1]
    P0 --> A[Consumer group A]
    P1 --> A
    P0 --> B[Consumer group B]
    P1 --> B
```

Партиция — упорядоченная последовательность записей. Offset — позиция внутри неё, а не глобальный ID и не время. Key помогает распределять сообщения по партициям; при стабильном partitioner и числе партиций одинаковые ключи обычно попадают в одну партицию. Глобального порядка между партициями и топиками нет.

| topic | partition | offset | key | value |
|---|---:|---:|---|---|
| sensors | 0 | 10 | A | temperature=21 |
| sensors | 0 | 11 | A | temperature=22 |
| sensors | 1 | 10 | B | temperature=19 |

Строки 1 и 3 — разные сообщения. Технический ключ: `(topic, partition, offset)` в рамках одного кластера и жизненного цикла топика. Бизнес-ключ — например, `event_id` внутри payload. Один бизнес-ID может иметь несколько offsets.

## Consumer Group, commit и lag

Consumer group распределяет партиции между участниками: в классической группе одну партицию в момент времени обрабатывает один consumer. Если consumers больше, чем partitions, часть останется без работы. Другая группа читает независимо. Для каждого студента нужны свои группы.

Committed offset — позиция следующей записи, с которой группа обычно продолжит чтение. Kafka end offset тоже обычно обозначает следующую позицию после доступных записей в выбранной семантике изоляции. Lag = end offset − committed offset. Это разница позиций, не всегда точное число пользовательских сообщений (например, при compaction, транзакциях).

**Предскажите:** для P0 end=120, commit=112; для P1 end=200, commit=195. Какой суммарный lag? Что изменится после запуска второй независимой группы?

## JSON и Avro

JSON человекочитаем, но содержит имена полей и не гарантирует строгую схему сам по себе. Avro кодирует значения бинарно по writer schema: меньше повторяющейся структуры, строго заданные типы, правила совместимости схем. Avro не является алгоритмом сжатия. Сравнение размеров проводить на одинаковых логических данных до и после транспортного сжатия отдельно.

Мини-схема датчика:

```json
{"type":"record","name":"Reading","fields":[
  {"name":"sensor_id","type":"string"},
  {"name":"temperature","type":"double"},
  {"name":"battery","type":["null","int"],"default":null}
]}
```

`long` — signed 64-bit, `int` — signed 32-bit, union допускает несколько типов, включая null. Default нужен для schema resolution при отсутствии поля у writer; не является проверкой бизнес-корректности. Avro-схема может разрешать отрицательные числа, даже если бизнес запрещает их.

В нашей лабораторной используется классический Confluent payload prefix: `magic byte (0) | schema ID (4 bytes, big-endian) | Avro binary payload`. Schema ID не равен номеру версии subject. Сама схема лежит в Registry. Обычный raw Avro, Avro container file и AvroConfluent — разные форматы.

```mermaid
sequenceDiagram
    participant P as Producer
    participant R as Schema Registry
    participant K as Kafka
    participant C as Consumer
    P->>R: Register schema
    R-->>P: Schema ID
    P->>K: Header + Avro payload
    K-->>C: Bytes
    C->>R: GET /schemas/ids/ID (cache miss)
    R-->>C: Writer schema
    Note over C: Deserialize and cache schema
```

## Как посмотреть схему и метаданные

Подставьте выданный URL и авторизацию, если требуется. Запросы чтения не меняют Registry:

```bash
curl --fail "$REGISTRY_URL/subjects"
curl --fail "$REGISTRY_URL/subjects/orders-value/versions/latest"
# ID из результата или из заголовка конкретного сообщения
curl --fail "$REGISTRY_URL/schemas/ids/$SCHEMA_ID"
```

Для Python `int.from_bytes(payload[1:5], 'big')` извлечёт ID только после проверки длины >= 5 и magic byte. При разных схемах нельзя декодировать весь топик последней схемой: нужна writer schema конкретного сообщения и, если требуется, совместимая reader schema. Не регистрируйте тестовые схемы в общем subject.

## Практика

- [ ] На учебной выборке выписать 10 координат Kafka, отметить одинаковые offsets в разных партициях.
- [ ] Найти в Registry subject `orders-value`, записать ID и версию; не изменять Registry.
- [ ] Сравнить длины JSON и Avro для одного учебного объекта; объяснить, что именно измерили.
- [ ] Изобразить движение offset при перезапуске consumer и при новой группе.

**Самопроверка:** почему key не гарантирует уникальность? Что означает `earliest`, если старые сообщения удалены? Как узнать схему сообщения с ID, отличным от latest? Почему схема не заменяет DQ?

Документация: [Kafka](https://kafka.apache.org/documentation/), [Confluent wire format](https://docs.confluent.io/platform/current/schema-registry/fundamentals/serdes-develop/overview.html), [Registry REST API](https://docs.confluent.io/platform/current/schema-registry/develop/api.html).
