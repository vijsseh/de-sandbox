FROM python:3.12.12-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    "confluent-kafka[avro,schemaregistry]==2.16.2"

COPY producer.py .

USER 10001

CMD ["python", "-u", "producer.py"]
