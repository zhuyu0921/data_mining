# Pinned Apache Airflow image for scheduling the platform-owned workflow runner.
# Elyra's native Airflow runtime is intentionally NOT installed or configured.

FROM apache/airflow:2.10.4-python3.12

USER airflow
COPY --chown=airflow:root airflow/dags /opt/airflow/dags
