# payflow

A learning project in distributed payment handling. Two independent services
talk over real HTTP, so idempotency, duplicates, slow calls, timeouts and
chaos can be studied end to end.

```
                 nginx (host)
        payflow.<domain>   provider.<domain>
               │                  │
        127.0.0.1:8021     127.0.0.1:8022
               ▼                  ▼
        ┌────────────┐  HTTP  ┌──────────────┐
        │  payflow   │──────▶│ provider-sim │   fake MFS provider
        │ (core app) │ X-API- │  (chaos/)    │
        └─────┬──────┘  Key   └──────┬───────┘
              │                      │
     ┌────────┴──────────────────────┴────────┐
     │ Postgres: db "payflow" │ db "provider" │  one role per service,
     │ LocalStack Secrets Manager             │  no cross-database access
     └────────────────────────────────────────┘
```

## Layout

```
payflow/
├── startapp.sh               the stack's entry point: up | down | logs | ps | rotate
├── compose.yaml              all containers + non-secret config
├── ruff.toml                 lint config shared by both services
│
├── app/                      SERVICE 1: payflow core (modular)
│   ├── main.py               app factory + lifespan (secrets -> DB -> clients)
│   ├── core/                 cross-cutting: config, logging, secrets, database
│   ├── modules/              feature modules (see modules/__init__.py)
│   │   └── health/
│   ├── integrations/
│   │   └── provider_sim/     HTTP client for the provider (key rotation aware)
│   ├── migrations/           Alembic (payflow DB only)
│   ├── tests/
│   ├── Dockerfile  requirements.txt  requirements-dev.txt
│
├── provider_sim/             SERVICE 2: fake MFS provider
│   ├── main.py
│   ├── core/                 config, logging, secrets, database, security (API keys)
│   ├── routes/               health, v1 (authenticated merchant API)
│   ├── chaos/                fault injection (empty, yours to build)
│   ├── migrations/           Alembic (provider DB only)
│   ├── tests/
│   ├── Dockerfile  requirements.txt  requirements-dev.txt
│
└── infra/
    ├── postgres/initdb/      creates per-service databases and roles
    ├── scripts/bootstrap-secrets.sh
    ├── rotation/             zero-downtime API key rotator (like a rotation Lambda)
    ├── nginx/                reverse proxy, one subdomain per service
    └── systemd/              boots the stack on VPS start
```

The services share no code. `core/secrets.py`, `core/database.py` and
`core/logging.py` are deliberately duplicated, so each service can change and
deploy on its own.

### Adding a payflow module

```
app/modules/payments/
    router.py      endpoints (thin)
    schemas.py     Pydantic models
    service.py     business logic; the only layer that calls other modules/integrations
    repository.py  DB queries
    models.py      SQLAlchemy models
```

Then add its router to `API_ROUTERS` in `app/modules/__init__.py`, and import
its models in `app/migrations/env.py`.

## Secrets

No secret lives in a file, an env var or an image. Config holds only the
secret *IDs*. Values are read from Secrets Manager at runtime.

| Secret ID                       | Shape                     | Read by                 |
|---------------------------------|---------------------------|-------------------------|
| `payflow/db`                    | RDS-style JSON            | payflow                 |
| `provider-sim/db`               | RDS-style JSON            | provider-sim            |
| `provider-sim/api-keys/payflow` | plain string              | payflow sends it, provider-sim verifies it |

`infra/scripts/bootstrap-secrets.sh` (run by `startapp.sh`) creates any missing
secret. DB passwords are generated, applied to Postgres with `ALTER ROLE`, then
stored. The Postgres superuser has a NULL password (initdb/99), so the
superuser can log in only through `docker compose exec`.

Switching to real AWS: remove the `AWS_*` entries from `compose.yaml` and give
each service an IAM role (or scoped credentials) that can read only its own
secrets. No code changes are needed.

### Zero-downtime API key rotation: `./startapp.sh rotate`

1. **create**: a new key is stored as `AWSPENDING`.
2. **set**: provider-sim accepts CURRENT, PENDING and PREVIOUS keys. The rotator waits out its 30 s cache TTL.
3. **test**: the rotator calls `/v1/ping` with the pending key. On failure it aborts and the current key stays untouched.
4. **finish**: `AWSCURRENT` moves to the new key, and the old key becomes `AWSPREVIOUS`, which is still accepted.

payflow picks up the new key when its cache expires. If provider-sim answers
401 first, payflow drops the cached key and retries once
(`integrations/provider_sim/client.py`).

### LocalStack caveats

- The image is pinned to `4.14.0`, the last one that runs without
  `LOCALSTACK_AUTH_TOKEN`. Newer images need a (free, non-commercial) account token.
- It is not persistent: secrets vanish when the container restarts. `startapp.sh`
  re-bootstraps them and restarts the apps, which is why systemd runs it at boot.
- If you wipe the Postgres volume while LocalStack keeps running, also run
  `./startapp.sh down` so the DB secrets get regenerated.

## Running

Needs Docker with Compose v2 and `openssl` (add yourself to the `docker` group, or use sudo).

```bash
./startapp.sh            # infra -> secrets -> build -> migrate -> provider-sim -> payflow
./startapp.sh logs
./startapp.sh rotate
./startapp.sh down
```

- payflow: http://127.0.0.1:8021/docs, health at `/health` and `/health/ready`
- provider-sim: http://127.0.0.1:8022/docs, `/v1/ping` (needs `X-API-Key`)

### Tests and lint (per service, no Docker needed)

```bash
cd app   # or provider_sim
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
.venv/bin/ruff check .. && .venv/bin/ruff format ..
```

### Migrations

```bash
docker compose run --rm payflow alembic revision --autogenerate -m "create payments"
# then copy the new file out, or bind-mount migrations/ while developing
```

## Deploying on a VPS

1. Put the repo at `/opt/payflow`.
2. Edit the subdomains in `infra/nginx/payflow.conf`. Copy it to `sites-available`,
   and copy `payflow-proxy.conf` to `/etc/nginx/snippets/`.
3. Run `certbot --nginx -d payflow.<domain> -d provider.<domain>`.
4. Install the stack as a service: `cp infra/systemd/payflow.service /etc/systemd/system/ && systemctl enable --now payflow`.

The apps bind only to `127.0.0.1`. Only nginx is public.
