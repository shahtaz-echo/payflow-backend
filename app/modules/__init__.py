"""Feature modules. Each one is a self-contained package:

    modules/<name>/
        router.py      HTTP endpoints (thin: validate, call service, map errors)
        schemas.py     Pydantic request/response models
        service.py     business logic; the only place that talks to other modules
        repository.py  DB queries for this module's tables
        models.py      SQLAlchemy models (also import in migrations/env.py)

Register a module's router in API_ROUTERS below; it is mounted under /api/v1.
"""

from fastapi import APIRouter

API_ROUTERS: list[APIRouter] = [
    # payments.router.router,
]
