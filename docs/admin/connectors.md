# Enterprise Data-Source Connectors

Administrators configure shared connections via `POST /services/dm-platform-api/api/connections`. Credentials are encrypted at rest with `SECRET_KEY` and are never returned to ordinary users.

Supported connectors:
- **PostgreSQL / GaussDB(DWS)** (`postgres`, `gaussdb`)
- **MySQL** (`mysql`)
- **Oracle** (`oracle`)
- **Hadoop / HDFS** (`hdfs`): metadata-only references restricted to administrator-approved path prefixes.
- **HTTP APIs** (`api`): named connections with allowed methods (`GET`/`POST`), timeouts, bounded response sizes, and pagination limits.
