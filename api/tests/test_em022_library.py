"""EM-022: the library between members, on its own tables (books, book_requests,
book_loans, book_wishlist_items, book_notifications). No Bureau screen.

A member proposes a book; a second borrows it and returns it; a third waits in the
queue and is alerted when the book is for them; a wishlist alerts on a new book.
"""
import pytest

from app.core.cache import list_cache
from app.models.library import Book, BookLoan, BookNotification, BookRequest
from tests.conftest import auth_headers, make_user


@pytest.fixture(autouse=True)
def _fresh_list_cache():
    list_cache.clear()
    yield
    list_cache.clear()


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()["data"]


def propose_book(client, owner, title="Les Essais"):
    return ok(
        client.post(
            "/api/v1/library/books",
            data={"title": title, "author": "Montaigne", "availabilityMode": "always"},
            headers=auth_headers(owner),
        )
    )


def notifications_of(db, user, type_):
    db.expire_all()
    return db.query(BookNotification).filter(BookNotification.user_id == user.id, BookNotification.type == type_).all()


def book_status(db, book_id):
    db.expire_all()
    return db.query(Book).filter(Book.id == book_id).one().status


def test_loan_and_waiting_list_between_members(client, db, resend):
    owner, borrower, waiting = make_user(db), make_user(db), make_user(db)

    # Proposing a book.
    book = propose_book(client, owner)
    assert book_status(db, book["id"]) == "available"

    # The first request is accepted at once, the second waits in the queue.
    first = ok(client.post(f"/api/v1/library/books/{book['id']}/request", headers=auth_headers(borrower)))
    second = ok(client.post(f"/api/v1/library/books/{book['id']}/request", headers=auth_headers(waiting)))
    assert first["status"] == "accepted" and second["status"] == "queued"
    assert book_status(db, book["id"]) == "reserved"
    assert notifications_of(db, owner, "owner_request_ready")

    # Loan: created by the owner, handover confirmed by both.
    loan = ok(client.post(f"/api/v1/library/requests/{first['id']}/create-loan", json={}, headers=auth_headers(owner)))
    ok(client.post(f"/api/v1/library/loans/{loan['id']}/confirm-handover/owner", headers=auth_headers(owner)))
    ok(client.post(f"/api/v1/library/loans/{loan['id']}/confirm-handover/borrower", headers=auth_headers(borrower)))
    assert book_status(db, book["id"]) == "loaned"
    mine = ok(client.get("/api/v1/library/loans/me", headers=auth_headers(borrower)))
    assert [item["id"] for item in mine["data"]] == [loan["id"]]

    # Return: started by the borrower, confirmed by the owner.
    ok(client.post(f"/api/v1/library/loans/{loan['id']}/initiate-return", headers=auth_headers(borrower)))
    ok(client.post(f"/api/v1/library/loans/{loan['id']}/confirm-return/owner", headers=auth_headers(owner)))
    db.expire_all()
    assert db.query(BookLoan).filter(BookLoan.id == loan["id"]).one().status == "completed"

    # The waiting member is next: their request is accepted and they are alerted.
    db.expire_all()
    assert db.query(BookRequest).filter(BookRequest.id == second["id"]).one().status == "accepted"
    assert book_status(db, book["id"]) == "reserved"
    alerts = notifications_of(db, waiting, "queue_offer")
    assert len(alerts) == 1 and alerts[0].payload_json["bookId"] == book["id"]
    listed = ok(client.get("/api/v1/library/notifications", headers=auth_headers(waiting)))
    assert any(n["type"] == "queue_offer" for n in listed["data"])


def test_a_member_cannot_request_twice_nor_their_own_book(client, db, resend):
    owner, member = make_user(db), make_user(db)
    book = propose_book(client, owner)
    assert client.post(f"/api/v1/library/books/{book['id']}/request", headers=auth_headers(owner)).status_code == 400
    ok(client.post(f"/api/v1/library/books/{book['id']}/request", headers=auth_headers(member)))
    assert client.post(f"/api/v1/library/books/{book['id']}/request", headers=auth_headers(member)).status_code == 400


def test_leaving_the_queue_alerts_the_next_one(client, db, resend):
    owner, first_member, next_member = make_user(db), make_user(db), make_user(db)
    book = propose_book(client, owner)
    first = ok(client.post(f"/api/v1/library/books/{book['id']}/request", headers=auth_headers(first_member)))
    ok(client.post(f"/api/v1/library/books/{book['id']}/request", headers=auth_headers(next_member)))

    ok(client.post(f"/api/v1/library/requests/{first['id']}/cancel", headers=auth_headers(first_member)))
    assert len(notifications_of(db, next_member, "queue_offer")) == 1


def test_wishlist_alerts_when_a_matching_book_is_proposed(client, db, resend):
    owner, reader = make_user(db), make_user(db)
    ok(client.post("/api/v1/library/wishlist", json={"title": "Les Essais", "author": "Montaigne"}, headers=auth_headers(reader)))
    propose_book(client, owner, title="Les Essais")
    assert notifications_of(db, reader, "wishlist_match")


def test_guests_have_no_library(client, db):
    guest = make_user(db, role="guest")
    from app.models.session import Session as SessionModel, SessionRegistration
    import uuid
    from datetime import date, timedelta

    session = SessionModel(id=uuid.uuid4(), title="S", type="workshop", date=date.today() + timedelta(days=2),
                           max_participants=5, registered=1, status="upcoming")
    db.add(session)
    db.commit()
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id))  # keeps the guest authenticated
    db.commit()
    assert client.get("/api/v1/library/books", headers=auth_headers(guest)).status_code == 403
