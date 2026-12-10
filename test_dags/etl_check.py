from datetime import datetime
from airflow import DAG
from airflow.operators.python import PythonOperator


def process():
    print("ETL test completed successfully")


with DAG(
    dag_id="etl_check",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    tags=["student-test"],
) as dag:
    PythonOperator(
        task_id="process",
        python_callable=process,
    )