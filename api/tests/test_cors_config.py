"""Default CORS origins of the API (EM-007).

The default is only used when no CORS_ORIGINS variable is set: on Vercel the
variable wins. These tests read the default itself, never the environment.
"""
from app.core.config import Settings

EXPECTED_DEFAULT_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:3000",
    "https://membres.manssuetude.com",
    "https://dev.membre.manssuetude.com",
]


def test_default_cors_origins_list():
    default = Settings.model_fields["CORS_ORIGINS"].default
    assert Settings.parse_cors_origins(default) == EXPECTED_DEFAULT_ORIGINS


def test_default_cors_origins_used_when_variable_is_absent(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert Settings(_env_file=None).CORS_ORIGINS == EXPECTED_DEFAULT_ORIGINS


def test_cors_origins_variable_replaces_the_default(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://example.test, https://other.example.test")
    assert Settings(_env_file=None).CORS_ORIGINS == [
        "https://example.test",
        "https://other.example.test",
    ]


def test_old_production_domain_is_not_a_default_origin():
    default = Settings.model_fields["CORS_ORIGINS"].default
    assert "https://membre.manssuetude.com" not in Settings.parse_cors_origins(default)
