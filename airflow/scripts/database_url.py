"""Build the metadata URL without interpreting password punctuation as URI syntax."""
import os
from urllib.parse import quote

if __name__ == "__main__":
    password = quote(os.environ["AIRFLOW_DB_PASSWORD"], safe="")
    print(f"postgresql+psycopg2://airflow:{password}@airflow-db:5432/airflow", end="")
