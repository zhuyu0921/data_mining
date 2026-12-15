.PHONY: test-backend compose-config dev-check

test-backend:
	cd backend && uv run --locked pytest -q

compose-config:
	POSTGRES_PASSWORD=dev-check-only \
	SECRET_KEY=dev-check-only-secret-key-0123456789abcdef \
	PLATFORM_DATA_HOST_PATH=/var/lib/dm-platform \
	JUPYTERHUB_CRYPT_KEY=dev-check-only-crypt-key \
	JUPYTERHUB_SERVICE_TOKEN=dev-check-only-service-token \
	HUB_ADMIN_USERS=admin \
	HUB_PUBLIC_URL=http://localhost:8000 \
	AIRFLOW_FERNET_KEY=dev-check-only-fernet-key \
	AIRFLOW_WEBSERVER_SECRET_KEY=dev-check-only-airflow-secret \
	AIRFLOW_API_USER=airflow \
	AIRFLOW_API_PASSWORD=dev-check-only-airflow-pass \
	docker compose config --quiet

dev-check:
	./scripts/dev-check.sh
