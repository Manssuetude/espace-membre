"""EM-026: em_api loses the v1 admin rights that no code uses any more (9e1f3a5c7b20, then
b3d5f7a9c1e2 for the Awards, themes and questionnaires) and keeps those a route still needs. Runs only when the em_api role exists."""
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


@pytest.mark.parametrize("table", ["session_objectives", "polls",
                                   "poll_questions", "poll_options", "users"])
def test_no_more_delete(table):
    assert not allowed(table, "DELETE")


@pytest.mark.parametrize("table, privilege", [
    ("commission_applications", "DELETE"),  # the member withdraws an application
    ("resources", "DELETE"),  # EM-021: the commission removes a resource
    ("session_registrations", "DELETE"),  # the member unregisters
    ("session_invites", "UPDATE"),  # the guest registration marks the invitation as used
    ("invitation_requests", "INSERT"),  # the member makes a request
    ("award_candidates", "INSERT"),  # the candidates follow the active commissions
    ("award_candidates", "DELETE"),
    ("award_settings", "UPDATE"),  # the Awards cron marks an announcement as sent
    ("questionnaire_responses", "INSERT"),  # the member answers
    ("questionnaire_answers", "UPDATE"),
    ("themes", "INSERT"),  # the member proposes a theme
    ("work_groups", "DELETE"),  # EM-071: Activités draws the groups again (c5e7a9b1d3f4)
    ("work_group_members", "DELETE"),  # and takes out a person who did not come
])
def test_the_rights_still_used_stay(table, privilege):
    assert allowed(table, privilege)


@pytest.mark.parametrize("table", ["sessions", "commissions", "locations", "polls"])
def test_reading_stays(table):
    assert allowed(table, "SELECT")


@pytest.mark.parametrize("table", ["polls", "poll_questions", "poll_options", "questionnaires",
                                   "questionnaire_questions", "questionnaire_options", "theme_proposal_windows",
                                   "award_categories", "award_winners", "user_award_wins"])
@pytest.mark.parametrize("privilege", ["INSERT", "UPDATE"])
def test_the_contents_written_by_the_eb_are_closed(table, privilege):
    """b3d5f7a9c1e2: the Awards, themes and questionnaires are written by the EB."""
    assert not allowed(table, privilege)


@pytest.mark.parametrize("table", ["themes", "questionnaires", "questionnaire_questions", "questionnaire_options",
                                   "questionnaire_responses", "questionnaire_answers", "award_categories",
                                   "award_winners", "award_votes", "user_award_wins"])
def test_no_more_delete_of_the_contents(table):
    assert not allowed(table, "DELETE")


def test_award_settings_is_no_longer_inserted():
    """The EB creates the row; the EM only reads it (and the cron updates its markers)."""
    assert not allowed("award_settings", "INSERT")
    with test_engine.connect() as connection:
        assert not connection.execute(
            text("SELECT has_sequence_privilege('em_api', 'public.award_settings_id_seq', 'USAGE')")
        ).scalar()


@pytest.mark.parametrize("table", ["questionnaires", "themes", "award_categories", "award_settings"])
def test_the_contents_are_still_read(table):
    assert allowed(table, "SELECT")


@pytest.mark.parametrize("table, privilege", [
    ("session_invites", "INSERT"),  # the EB creates the invitations (EB-037)
    ("invitation_requests", "UPDATE"),  # the EB answers the requests (EB-112)
])
def test_the_invitations_written_by_the_eb_are_closed(table, privilege):
    assert not allowed(table, privilege)
