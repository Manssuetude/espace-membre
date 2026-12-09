"""Guards the Alembic history: two migrations sharing a revision id or a parent split it into
several heads, and `alembic upgrade head` then refuses to run."""
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def test_migration_history_has_a_single_head():
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))

    heads = ScriptDirectory.from_config(config).get_heads()

    assert len(heads) == 1, f"Several Alembic heads: {heads}"
