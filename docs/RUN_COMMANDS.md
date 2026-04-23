# Run Commands

## Launcher

Demo mode:

```powershell
.\start-vigil.ps1 -Mode demo_local
```

Customer mode:

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:DATABASE_URL = "postgresql://<db_user>:<db_password>@127.0.0.1:5432/vigil"
.\start-vigil.ps1 -Mode customer_local
```

Replace `<db_user>` and `<db_password>` with the real values. Do not keep the angle brackets, and percent-encode reserved URL characters in the password such as `#` to `%23`.

Pi-lite mode:

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
.\start-vigil.ps1 -Mode pi_lite
```

Skip dependency/bootstrap work if the environment is already prepared:

```powershell
.\start-vigil.ps1 -Mode demo_local -SkipBootstrap
```

The launcher seeds the supported demo users automatically in `demo_local`.

## Bootstrap

```powershell
.\scripts\bootstrap.ps1 -Mode demo_local
$env:DATABASE_URL = "postgresql://<db_user>:<db_password>@127.0.0.1:5432/vigil"
.\scripts\bootstrap.ps1 -Mode customer_local
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
.\scripts\bootstrap.ps1 -Mode pi_lite
```

## Preflight

```powershell
python -m scripts.preflight run --mode demo_local
python -m scripts.preflight run --mode customer_local
python -m scripts.preflight run --mode pi_lite
```

## Demo Data

```powershell
python -m scripts.demo_data --mode demo_local seed
python -m scripts.demo_data --mode demo_local reset
python -m scripts.demo_data --mode demo_local reset --include-media --include-reports
```

## Backend

```powershell
python -m alembic upgrade head
python -m backend.app
```

## Frontend

```powershell
cd frontend
npm install
npm run typecheck
npm run lint
npm run build
npm run dev
```

## Tests

```powershell
python -m pytest -q
```

## URLs

- Frontend: `http://localhost:3000`
- Backend: `http://127.0.0.1:5000`
- Backend health: `http://127.0.0.1:5000/api/health`

## Runbooks

- `docs/runbooks/README.md`
