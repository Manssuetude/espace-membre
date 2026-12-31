"""EM-066: one Vercel project in Services mode (root vercel.json), health route, pooler.

The routing rules of vercel.json are checked here the way Vercel reads them: rewrites in
order, the first matching source wins. Sources are path-to-regexp patterns; the ones used
here are plain regular expressions once the leading "/" is matched, so Python's re can
evaluate them.
"""
import json
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from sqlalchemy.pool import NullPool

from app.api.v1.health import database_is_reachable
from app.database import TRANSACTION_POOLER_PORT, engine_options
from app.main import app as fastapi_app

REPO_ROOT = Path(__file__).resolve().parents[2]
VERCEL_JSON = REPO_ROOT / "vercel.json"


@pytest.fixture(scope="module")
def vercel_config() -> dict:
    return json.loads(VERCEL_JSON.read_text(encoding="utf-8"))


def route_target(config: dict, path: str) -> dict:
    """Destination of the first root rewrite whose source matches path."""
    for rule in config["rewrites"]:
        if re.fullmatch(rule["source"], path):
            return rule["destination"]
    raise AssertionError(f"no rewrite for {path}")


def test_two_services_from_the_repo_root(vercel_config):
    services = vercel_config["services"]
    assert set(services) == {"web", "api"}
    assert services["web"]["root"] == "web/"
    assert services["web"]["framework"] == "vite"
    assert services["api"]["root"] == "api/"
    assert services["api"]["framework"] == "fastapi"
    assert services["api"]["entrypoint"] == "app.main:app"
    assert services["api"]["functions"]["**/*.py"]["maxDuration"] == 60
    assert vercel_config["regions"] == ["dub1"]


def test_no_ignore_command_in_vercel_json(vercel_config):
    """In the EB, ignoreCommand with services skipped the API's dependency install
    ("No module named 'fastapi'"). The Ignored Build Step is set in the dashboard."""
    assert "ignoreCommand" not in VERCEL_JSON.read_text(encoding="utf-8")


def web_rewrite(config: dict, path: str):
    """Destination of the first rewrite of the web service whose source matches path, or
    None: the path is then served as the file it names, or as a 404."""
    for rule in config["services"]["web"].get("rewrites", []):
        if re.fullmatch(rule["source"], path):
            return rule["destination"]
    return None


def test_root_rules_only_pick_the_service(vercel_config):
    """In Services mode, a root destination {"service": "web", "path": "/index.html"} did not
    serve index.html: every deep address gave Vercel's 404. The SPA fallback belongs to the
    web service, and the root rules only choose the service, /api/ first."""
    assert vercel_config["rewrites"] == [
        {"source": "/api/(.*)", "destination": {"service": "api"}},
        {"source": "/(.*)", "destination": {"service": "web"}},
    ]


@pytest.mark.parametrize(
    "path",
    ["/api/health", "/api/v1/health", "/api/v1/auth/send-otp", "/api/docs", "/api/v1/awards/cron/tick"],
)
def test_api_paths_go_to_the_api_service(vercel_config, path):
    assert route_target(vercel_config, path) == {"service": "api"}


@pytest.mark.parametrize(
    "path",
    ["/", "/auth/login", "/auth/verify-otp", "/invitation/AbC123", "/sessions/42", "/une/adresse/inconnue"],
)
def test_app_paths_fall_back_to_index_html(vercel_config, path):
    assert route_target(vercel_config, path) == {"service": "web"}
    assert web_rewrite(vercel_config, path) == "/index.html"


@pytest.mark.parametrize(
    "path", ["/logo.png", "/assets/index-abc123.js", "/assets/inexistant.js", "/favicon.ico"]
)
def test_files_are_not_rewritten(vercel_config, path):
    """A missing file must give a real 404, not index.html served as a script or an image."""
    assert route_target(vercel_config, path) == {"service": "web"}
    assert web_rewrite(vercel_config, path) is None


def test_cron_targets_a_get_route_of_the_api(vercel_config):
    get_paths = {
        route.path
        for route in fastapi_app.routes
        if isinstance(route, APIRoute) and "GET" in route.methods
    }
    for cron in vercel_config["crons"]:
        assert cron["path"] in get_paths


def test_every_api_route_starts_with_api():
    """Vercel passes the full path, /api included, to FastAPI. The old /health and / stay
    for the v1 projects, which still serve main."""
    legacy = {"/", "/health"}
    for route in fastapi_app.routes:
        if isinstance(route, APIRoute) and route.path not in legacy:
            assert route.path.startswith("/api/"), route.path


def test_python_is_pinned_to_3_12():
    assert (REPO_ROOT / "api" / ".python-version").read_text().strip() == "3.12"


def test_v1_project_files_are_kept():
    """main still deploys with the old projects, whose Root Directory is api/ or web/."""
    assert (REPO_ROOT / "api" / "vercel.json").is_file()
    assert (REPO_ROOT / "web" / "vercel.json").is_file()


# Health route


@pytest.mark.parametrize("path", ["/api/health", "/api/v1/health"])
def test_health_ok(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_without_database_answers_503_without_detail(client):
    fastapi_app.dependency_overrides[database_is_reachable] = lambda: False
    try:
        response = client.get("/api/v1/health")
    finally:
        fastapi_app.dependency_overrides.pop(database_is_reachable, None)
    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "error"}


# Connection to the database


def test_transaction_pooler_uses_no_pool():
    url = f"postgresql://em_api.ref:pw@pooler.example.com:{TRANSACTION_POOLER_PORT}/postgres"
    options = engine_options(url)
    assert options["poolclass"] is NullPool
    assert options["connect_args"]["application_name"] == "espace-membre-api"


def test_direct_or_session_connection_keeps_a_pool():
    options = engine_options("postgresql://em_api:pw@localhost:5432/manssu_local")
    assert "poolclass" not in options
    assert options["pool_pre_ping"] is True


def test_only_main_deploys_on_push(vercel_config):
    """100 deployments a day for the whole Vercel account: no branch deploys on push but main.
    The dev (develop) is deployed by the Deploy Hook at the end of a series (README)."""
    assert vercel_config["git"]["deploymentEnabled"] == {"**": False, "develop": False, "main": True}
