"""EM-026: em_api loses the v1 admin rights that no code uses any more (9e1f3a5c7b20) and
keeps those a route still needs. Runs only when the em_api role exists."""
import pytest
from sqlalchemy import text

from tests.conftest import TEST_APP_DATABASE_URL, test_engine

pytestmark = pytest.mark.skipif(not TEST_APP_DATABASE_URL, reason="em_api rights are set only with TEST_APP_DATABASE_URL")


def allowed(table, privilege):
    with test_engine.connect() as connection:
        return connection.execute(
            text("SELECT has_table_privilege('em_api', :t, :p)"), {"t": f"public.{table}", "p": privilege}
        ).scalar()


@pytest.mark.parametrize("table", ["sessions", "locations", "commissions", "commission_members"])
@pytest.mark.parametrize("privilege", ["INSERT", "UPDATE", "DELETE"])
def test_the_tables_written_by_the_eb_only_are_closed(table, privilege):
    assert not allowed(table, privilege)


@pytest.mark.parametrize("table", ["session_objectives", "work_groups", "work_group_members", "polls",
                                   "poll_questions", "poll_options", "users"])
def test_no_more_delete(table):
    assert not allowed(table, "DELETE")


@pytest.mark.parametrize("table, privilege", [
    ("commission_applications", "DELETE"),  # the member withdraws an application
    ("resources", "DELETE"),  # EM-021: the commission removes a resource
    ("session_registrations", "DELETE"),  # the member unregisters
    ("award_settings", "INSERT"),  # v1 admin of the Awards, still in the EM
    ("polls", "INSERT"),  # the theme poll of the v1 admin of themes
    ("session_invites", "INSERT"),  # invitations
])
def test_the_rights_still_used_stay(table, privilege):
    assert allowed(table, privilege)


@pytest.mark.parametrize("table", ["sessions", "commissions", "locations", "polls"])
def test_reading_stays(table):
    assert allowed(table, "SELECT")
