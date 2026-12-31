"""EM-087: the library answers exactly as before its split by sub-domain.

tests/fixtures/em087_library_reference.json was written from the code before EM-087:
- the library route table (order, path, methods, endpoint name);
- a scenario that calls every library route (books, queue, loans, wishlist, alerts and
  reminders, plus refusals), with the HTTP status and JSON of each answer. Ids become
  stable tokens (<id1>, <id2>... in order of appearance), dates and times become markers.
Regenerate only for an intended change of the library:  EM087_WRITE=1 pytest tests/test_em087_library_reference.py
"""
import json
import os
import re
from pathlib import Path

import pytest

from app.core.cache import list_cache
from app.main import app
from tests.conftest import auth_headers, make_user

REFERENCE = Path(__file__).parent / "fixtures" / "em087_library_reference.json"
PREFIX = "/api/v1/library"

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
DATETIME = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


class Recorder:
    def __init__(self, client):
        self.client = client
        self.steps = []
        self.ids = {}

    def _normalize(self, value):
        if isinstance(value, dict):
            return {k: self._normalize(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self._normalize(v) for v in value]
        if isinstance(value, str):
            value = UUID.sub(lambda m: self.ids.setdefault(m.group(0), f"<id{len(self.ids) + 1}>"), value)
            value = DATETIME.sub("<datetime>", value)
            return DATE.sub("<date>", value)
        return value

    def call(self, label, method, path, user, **kwargs):
        response = self.client.request(method, PREFIX + path, headers=auth_headers(user), **kwargs)
        try:
            body = response.json()
        except ValueError:
            body = response.text
        self.steps.append({"step": label, "status": response.status_code, "body": self._normalize(body)})
        return body.get("data") if isinstance(body, dict) else None


def _route_table():
    return [
        {"path": r.path, "methods": sorted(r.methods), "name": r.name}
        for r in app.routes
        if getattr(r, "path", "").startswith(PREFIX)
    ]


def _scenario(client, db):
    owner = make_user(db, email="owner@example.com")
    borrower = make_user(db, email="borrower@example.com")
    waiting = make_user(db, email="waiting@example.com")
    admin = make_user(db, role="admin", email="admin@example.com")
    guest = make_user(db, role="guest", email="guest@example.com")
    r = Recorder(client)

    # Wishlist, before the matching book exists.
    item = r.call("wishlist create", "POST", "/wishlist", waiting, json={"title": "Les Essais", "author": "Montaigne"})
    r.call("wishlist other", "POST", "/wishlist", borrower, json={"title": "Phèdre"})
    r.call("wishlist mine", "GET", "/wishlist/me", waiting)
    r.call("wishlist update", "PATCH", f"/wishlist/{item['id']}", waiting, json={"author": "Michel de Montaigne"})

    # Books.
    book = r.call("book create", "POST", "/books", owner, data={
        "title": "Les Essais", "author": "Michel de Montaigne", "description": "Trois livres",
        "comment": "Bon état", "category": "philosophy", "pageCount": "900", "language": "fr",
        "condition": "good", "availabilityMode": "always", "defaultLoanDays": "21",
    })
    other = r.call("book create 2", "POST", "/books", owner, data={"title": "Le Banquet", "author": "Platon"})
    third = r.call("book create 3", "POST", "/books", borrower, data={"title": "Candide", "author": "Voltaire", "pageCount": "150"})
    r.call("book create invalid", "POST", "/books", owner, data={"title": "Sans auteur"})
    r.call("books list", "GET", "/books", borrower)
    r.call("books search", "GET", "/books", borrower, params={"search": "essais"})
    r.call("books category", "GET", "/books", borrower, params={"category": "philosophy"})
    r.call("books available", "GET", "/books", borrower, params={"availableOnly": "true", "page": 1, "limit": 2})
    r.call("books mine", "GET", "/books/mine", owner)
    r.call("book detail", "GET", f"/books/{book['id']}", borrower)
    r.call("book missing", "GET", "/books/00000000-0000-0000-0000-000000000000", borrower)
    r.call("book update", "PATCH", f"/books/{other['id']}", owner, data={"description": "Dialogue", "pageCount": "120"})
    r.call("book update not owner", "PATCH", f"/books/{other['id']}", borrower, data={"description": "x"})
    r.call("book availability", "PATCH", f"/books/{other['id']}/availability", owner, json={"availabilityMode": "always"})
    r.call("wishlist after match", "GET", "/wishlist/me", waiting)

    # Queue.
    r.call("request own book", "POST", f"/books/{book['id']}/request", owner)
    first = r.call("request first", "POST", f"/books/{book['id']}/request", borrower)
    second = r.call("request second", "POST", f"/books/{book['id']}/request", waiting)
    r.call("request twice", "POST", f"/books/{book['id']}/request", waiting)
    r.call("book requests", "GET", f"/books/{book['id']}/requests", owner)
    r.call("book requests not owner", "GET", f"/books/{book['id']}/requests", waiting)

    # Loan of the first request.
    loan = r.call("loan create", "POST", f"/requests/{first['id']}/create-loan", owner, json={})
    r.call("loan create twice", "POST", f"/requests/{first['id']}/create-loan", owner, json={})
    r.call("loan detail", "GET", f"/loans/id/{loan['id']}", borrower)
    r.call("loans mine", "GET", "/loans/me", borrower)
    r.call("loans mine owner", "GET", "/loans/me", owner)
    r.call("handover borrower first", "POST", f"/loans/{loan['id']}/confirm-handover/borrower", borrower)
    r.call("handover owner", "POST", f"/loans/{loan['id']}/confirm-handover/owner", owner)
    r.call("handover borrower", "POST", f"/loans/{loan['id']}/confirm-handover/borrower", borrower)
    r.call("reminders not admin", "POST", "/loans/reminders/due", owner)
    r.call("reminders", "POST", "/loans/reminders/due", admin, params={"daysBefore": 30})
    r.call("return by owner", "POST", f"/loans/{loan['id']}/initiate-return", waiting)
    r.call("return", "POST", f"/loans/{loan['id']}/initiate-return", borrower)
    r.call("return confirm", "POST", f"/loans/{loan['id']}/confirm-return/owner", owner)
    r.call("book after return", "GET", f"/books/{book['id']}", waiting)

    # The second request is now offered: loan then cancel it.
    r.call("book requests after", "GET", f"/books/{book['id']}/requests", owner)
    loan2 = r.call("loan 2 create", "POST", f"/requests/{second['id']}/create-loan", owner, json={"loanDays": 10})
    r.call("loan 2 cancel by other", "POST", f"/loans/{loan2['id']}/cancel", borrower)
    r.call("loan 2 cancel", "POST", f"/loans/{loan2['id']}/cancel", owner)

    # Cancel and expire requests.
    req3 = r.call("request third", "POST", f"/books/{third['id']}/request", waiting)
    req4 = r.call("request fourth", "POST", f"/books/{third['id']}/request", owner)
    r.call("expire not admin", "POST", f"/requests/{req4['id']}/expire", owner)
    r.call("expire", "POST", f"/requests/{req4['id']}/expire", admin)
    r.call("cancel by other", "POST", f"/requests/{req3['id']}/cancel", owner)
    r.call("cancel", "POST", f"/requests/{req3['id']}/cancel", waiting)

    # Alerts.
    alerts = r.call("notifications", "GET", "/notifications", waiting)
    r.call("notifications unread", "GET", "/notifications", owner, params={"unreadOnly": "true"})
    first_alert = (alerts or {}).get("data", [])
    if first_alert:
        r.call("notification read", "POST", f"/notifications/{first_alert[0]['id']}/read", waiting)
        r.call("notification read by other", "POST", f"/notifications/{first_alert[0]['id']}/read", owner)

    # Deletions and guest.
    r.call("wishlist delete by other", "DELETE", f"/wishlist/{item['id']}", borrower)
    r.call("wishlist delete", "DELETE", f"/wishlist/{item['id']}", waiting)
    r.call("book delete not owner", "DELETE", f"/books/{other['id']}", borrower)
    r.call("book delete", "DELETE", f"/books/{other['id']}", owner)
    r.call("books guest", "GET", "/books", guest)
    return r.steps


def test_library_route_table_is_unchanged():
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    assert _route_table() == reference["routes"]


def test_library_answers_are_unchanged(client, db, resend):
    steps = _scenario(client, db)
    if os.environ.get("EM087_WRITE") == "1":
        REFERENCE.write_text(
            json.dumps({"routes": _route_table(), "scenario": steps}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))["scenario"]
    assert [s["step"] for s in steps] == [s["step"] for s in reference]
    for got, expected in zip(steps, reference):
        assert got == expected, got["step"]
