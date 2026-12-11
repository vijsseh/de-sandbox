FROM apache/airflow:2.10.5-python3.12

RUN pip install --no-cache-dir \
    "apache-airflow==2.10.5" \
    "apache-airflow-providers-amazon==9.2.0" \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-2.10.5/constraints-3.12.txt"

COPY --chown=airflow:root airflow/init_connections.py /opt/airflow/init_connections.py
