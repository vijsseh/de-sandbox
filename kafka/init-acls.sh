#!/usr/bin/env bash
set -euo pipefail

cat > /tmp/admin.properties <<EOF
security.protocol=SASL_PLAINTEXT
sasl.mechanism=PLAIN
sasl.jaas.config=org.apache.kafka.common.security.plain.PlainLoginModule required username="admin" password="${KAFKA_ADMIN_PASSWORD}";
EOF

acl() {
  /opt/kafka/bin/kafka-acls.sh --bootstrap-server kafka:9092 --command-config /tmp/admin.properties "$@"
}

until /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --command-config /tmp/admin.properties --list >/dev/null 2>&1; do
  sleep 2
done

acl --add --allow-principal User:student-readonly --operation Read --operation Describe --topic orders --topic student-events
acl --add --allow-principal User:student-readonly --operation Describe --cluster
acl --add --allow-principal User:student-readonly --operation Read --group '*'
acl --add --allow-principal User:producer --operation Write --operation Describe --topic orders
acl --add --allow-principal User:portal --operation Write --operation Describe --topic student-events

echo 'Kafka ACLs initialized'
