from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

def process_data():
    print("Обрабатываем данные...")

default_args = {
    "owner": "data_team",
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="daily_example_dag",
    default_args=default_args,
    start_date=datetime(2026, 1, 1),
    schedule="@daily",
    catchup=False,
) as dag:
    extract = BashOperator(
        task_id="extract_data",
        bash_command="echo 'Забираем данные...'",
    )

    transform = PythonOperator(
        task_id="transform_data",
        python_callable=process_data,
    )

    load = BashOperator(
        task_id="load_data",
        bash_command="echo 'Загружаем данные...'",
    )

    extract >> transform >> load
