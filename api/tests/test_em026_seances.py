"""EM-026, sessions step: the v1 admin of sessions, registrants, presences, polls and rooms
left the EM. The Espace Bureau creates, edits and cancels sessions, takes the presences, runs
the polls (EB-025 to EB-032) and manages the rooms (Paramètres, EB-030). What members use stays.
"""
import pytest

from app.main import app

REMOVED = [
    ("POST", "/api/v1/sessions"),
    ("PATCH", "/api/v1/sessions/{session_id}"),
    ("DELETE", "/api/v1/sessions/{session_id}"),
    ("POST", "/api/v1/sessions/{session_id}/cancel"),
    ("POST", "/api/v1/sessions/{session_id}/attendance/{user_id}"),
    ("POST", "/api/v1/sessions/{session_id}/remind-ratings"),
    ("POST", "/api/v1/polls"),
    ("PATCH", "/api/v1/polls/{poll_id}"),
    ("DELETE", "/api/v1/polls/{poll_id}"),
    ("POST", "/api/v1/polls/{poll_id}/close"),
    ("POST", "/api/v1/polls/{poll_id}/remind"),
    ("POST", "/api/v1/locations"),
    ("PATCH", "/api/v1/locations/{location_id}"),
    ("DELETE", "/api/v1/locations/{location_id}"),
]

KEPT = [
    ("GET", "/api/v1/sessions"),
    ("GET", "/api/v1/sessions/{session_id}"),
    ("POST", "/api/v1/sessions/{session_id}/register"),
    ("DELETE", "/api/v1/sessions/{session_id}/register"),
    ("POST", "/api/v1/sessions/{session_id}/rate"),
    ("GET", "/api/v1/sessions/{session_id}/groups"),
    ("POST", "/api/v1/sessions/{session_id}/groups"),  # back for Activités (EM-071)
    ("GET", "/api/v1/polls"),
    ("GET", "/api/v1/polls/{poll_id}"),
    ("POST", "/api/v1/polls/{poll_id}/vote"),
    ("GET", "/api/v1/locations"),
    ("GET", "/api/v1/locations/{location_id}"),
    ("POST", "/api/v1/attendance/scan"),
]


def routes():
    return {(method, route.path) for route in app.routes for method in getattr(route, "methods", ())}


@pytest.mark.parametrize("method, path", REMOVED)
def test_the_admin_route_is_gone(method, path):
    assert (method, path) not in routes()


@pytest.mark.parametrize("method, path", KEPT)
def test_the_member_route_stays(method, path):
    assert (method, path) in routes()
