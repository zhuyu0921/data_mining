# Administrator Algorithm Package Registry

Only platform administrators can publish algorithm packages (`POST /services/dm-platform-api/api/packages`).

Each package consists of:
1. A Python wheel (`.whl`) built offline with all approved dependencies.
2. A JSON/YAML manifest declaring `id`, `version`, `display_name`, `entry_point`, typed `inputs`/`outputs`, parameter schema, and `wheel_sha256`.

Published `(id, version)` pairs are **immutable** (re-publishing returns `409 Conflict`). Once published, regular users can download/import the package in Python notebooks and drag the registered typed operator onto the platform Operator Canvas. Packages are not registered as Elyra custom components and runtime `pip install` from public indexes is disabled.
