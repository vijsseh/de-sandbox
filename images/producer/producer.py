#!/usr/bin/env python3
"""Streaming lab producer: JSON views/payments and Avro orders."""
import argparse, json, os, random, signal, sys, time
from confluent_kafka import Producer
from confluent_kafka.schema_registry import SchemaRegistryClient
from confluent_kafka.schema_registry.avro import AvroSerializer
from confluent_kafka.serialization import MessageField, SerializationContext

ORDER_SCHEMA = json.dumps({"type":"record","name":"OrderEvent","fields":[
    {"name":"event_id","type":"string"},{"name":"order_id","type":"long"},
    {"name":"user_id","type":"long"},{"name":"product_id","type":"long"},
    {"name":"quantity","type":"int"},{"name":"amount_minor","type":"long"},
    {"name":"event_ts_ms","type":"long"},{"name":"view_id","type":["null","string"],"default":None},
    {"name":"sent_at_ms","type":["null","long"],"default":None},
    {"name":"experiment_id","type":["null","string"],"default":None}]})
running = True

def stop(_signum, _frame):
    global running
    running = False

def delivery_report(error, message):
    if error:
        print(f"Delivery failed: {error}", file=sys.stderr, flush=True)
    else:
        print(f"Delivered: {message.topic()}[{message.partition()}]@{message.offset()}", flush=True)

def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--bootstrap-servers", default=os.getenv("KAFKA_BROKERS", "kafka:9092"))
    p.add_argument("--schema-registry", default=os.getenv("SCHEMA_REGISTRY_URL", "http://schema-registry:8081"))
    p.add_argument("--rate", type=int, default=int(os.getenv("PRODUCER_RATE", "10")))
    p.add_argument("--seconds", type=int, default=None)
    p.add_argument("--seed", type=int, default=42)
    return p.parse_args()

def run(args):
    global running
    random.seed(args.seed)
    producer = Producer({"bootstrap.servers": args.bootstrap_servers, "client.id":"streaming-lab-producer",
                         "enable.idempotence":True, "acks":"all", "compression.type":"lz4"})
    registry = SchemaRegistryClient({"url": args.schema_registry})
    avro = AvroSerializer(registry, ORDER_SCHEMA, conf={"auto.register.schemas": True})
    context = SerializationContext("orders", MessageField.VALUE)
    experiment_id = os.getenv("EXPERIMENT_ID", "training")
    order_id, started = 1, time.monotonic()
    try:
        while running and (args.seconds is None or time.monotonic() - started < args.seconds):
            now = time.time_ns() // 1_000_000
            view_id, user_id, product_id = f"view-{order_id}", random.randint(1,10000), random.randint(1,1000)
            order = {"event_id":f"order-{order_id}","order_id":order_id,"user_id":user_id,"product_id":product_id,
                     "quantity":1,"amount_minor":10000+product_id*490,"event_ts_ms":now,"view_id":view_id,
                     "sent_at_ms":now,"experiment_id":experiment_id}
            values = [("product_views",user_id,{"event_id":view_id,"user_id":user_id,"product_id":product_id,"event_ts_ms":now}),
                      ("orders",order_id,order),("payments",order_id,{"event_id":f"payment-{order_id}","order_id":order_id,
                      "user_id":user_id,"product_id":product_id,"amount_minor":order["amount_minor"],"status":"success","event_ts_ms":now})]
            for topic, key, value in values:
                payload = avro(value, context) if topic == "orders" else json.dumps(value).encode()
                producer.produce(topic, key=str(key), value=payload, timestamp=now,
                                 headers={"experiment_id":experiment_id}, callback=delivery_report)
            producer.poll(0); order_id += 1; time.sleep(1 / max(args.rate, 1))
    finally:
        producer.flush(30)

if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop); run(parse_args())
