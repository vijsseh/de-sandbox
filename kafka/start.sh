#!/usr/bin/env bash
set -euo pipefail

cat > /tmp/kafka_server_jaas.conf <<EOF
KafkaServer {
  org.apache.kafka.common.security.plain.PlainLoginModule required
  username="admin"
  password="${KAFKA_ADMIN_PASSWORD}"
  user_admin="${KAFKA_ADMIN_PASSWORD}"
  user_student-readonly="${KAFKA_READONLY_PASSWORD}"
  user_producer="${KAFKA_PRODUCER_PASSWORD}"
  user_portal="${KAFKA_PORTAL_PASSWORD}";
};
EOF

export KAFKA_OPTS="-Djava.security.auth.login.config=/tmp/kafka_server_jaas.conf"
exec /etc/kafka/docker/run
