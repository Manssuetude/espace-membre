"""
Library routes (EM-022), mounted under /api/v1/library by app/main.py.

One module per sub-domain (EM-087), included in the order of the former library.py so
that the route table stays the same (tests/test_em087_library_reference.py).
"""
from fastapi import APIRouter

from app.api.v1.library import alerts, books, loans, queue, wishlist

router = APIRouter()
for _module in (books, queue, loans, wishlist, alerts):
    router.include_router(_module.router)
