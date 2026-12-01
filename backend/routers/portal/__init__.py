"""Faculty web-portal API, split by feature area.

`backend.routers.portal` is kept as the single import point used by `main.py` and
the tests. The individual routers live in sibling modules.
"""
from fastapi import APIRouter

from . import admin, audit, batches, records
from .batches import VerifyIn
from .records import _academic_year, _like, _records_where

router = APIRouter(prefix="/api/portal")
router.include_router(batches.router)
router.include_router(records.router)
router.include_router(audit.router)
router.include_router(admin.router)

__all__ = ["router", "VerifyIn", "_academic_year", "_like", "_records_where"]
