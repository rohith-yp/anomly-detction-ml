# Runtime Folder

This folder holds local machine state created while running VIGIL.

- `vigil.db`
  Default demo/dev SQLite database when `DATABASE_URL` is unset.
- `customer-local-test.db`
  Local scratch database moved out of the repo root during layout cleanup.

Runtime databases are not source-controlled truth. The supported schema is defined by Alembic migrations under `alembic/`.
