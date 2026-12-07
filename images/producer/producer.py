import json
import os
import random
import signal
import time
import uuid

from datetime import datetime, timezone
from confluent_kafka import Producer


BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "kafka:9092"
)

TOPIC = os.getenv("KAFKA_TOPIC", "orders")
INTERVAL = float(os.getenv("PRODUCER_INTERVAL", "2"))

running = True


def shutdown(signum, frame):
    global running
    running = False


signal.signal(signal.SIGTERM, shutdown)
signal.signal(signal.SIGINT, shutdown)


producer = Producer({
    "bootstrap.servers": BOOTSTRAP_SERVERS,
    "client.id": "de-sandbox-orders-producer",
    "acks": "all",
    "security.protocol": os.getenv("KAFKA_SECURITY_PROTOCOL", "PLAINTEXT"),
    "sasl.mechanisms": os.getenv("KAFKA_SASL_MECHANISMS", "PLAIN"),
    "sasl.username": os.getenv("KAFKA_SASL_USERNAME", ""),
    "sasl.password": os.getenv("KAFKA_SASL_PASSWORD", ""),
})


def delivery_report(err, msg):
    if err is not None:
        print(f"Delivery failed: {err}", flush=True)
    else:
        print(
            f"Delivered: topic={msg.topic()}, "
            f"partition={msg.partition()}, "
            f"offset={msg.offset()}",
            flush=True
        )


categories = [
    "electronics",
    "books",
    "clothing",
    "home"
]

statuses = [
    "created",
    "paid",
    "shipped",
    "delivered"
]


def generate_order():
    return {
        "order_id": str(uuid.uuid4()),
        "customer_id": random.randint(1, 100),
        "category": random.choice(categories),
        "amount": round(random.uniform(100, 20000), 2),
        "status": random.choice(statuses),
        "created_at": datetime.now(timezone.utc).isoformat()
    }


print(
    f"Producer started: {BOOTSTRAP_SERVERS}, "
    f"topic={TOPIC}",
    flush=True
)

try:
    while running:
        order = generate_order()

        producer.produce(
            topic=TOPIC,
            key=str(order["customer_id"]),
            value=json.dumps(order).encode("utf-8"),
            callback=delivery_report
        )

        producer.poll(0)

        print(f"Generated: {order}", flush=True)

        time.sleep(INTERVAL)

finally:
    remaining = producer.flush(10)
    print(f"Producer stopped; undelivered messages: {remaining}", flush=True)
