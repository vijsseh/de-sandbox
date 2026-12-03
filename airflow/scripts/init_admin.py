"""Create the initial admin; preserve existing users and propagate failures."""
import os

from airflow.www.app import create_app

app = create_app()
with app.app_context():
    security = app.appbuilder.sm
    username = os.environ["AIRFLOW_ADMIN_USERNAME"]
    if security.find_user(username=username):
        print("Administrator account already exists; leaving its password unchanged.")
    else:
        role = security.find_role("Admin")
        if role is None:
            raise RuntimeError("Airflow Admin role is missing")
        user = security.add_user(
            username=username,
            first_name="Local",
            last_name="Admin",
            email=os.environ["AIRFLOW_ADMIN_EMAIL"],
            role=role,
            password=os.environ["AIRFLOW_ADMIN_PASSWORD"],
        )
        if not user:
            raise RuntimeError("Failed to create the Airflow administrator")
        print("Administrator created.")
