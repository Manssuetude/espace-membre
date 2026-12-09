"""EM-020 / EM-022: server side members list for the "Gestion des membres actifs" page and its
Excel export. Readable by admins and by the Secretariat, Bureau and Integration commissions."""
import io
import uuid
import zipfile

import openpyxl
import pytest

from app.models.commission import Commission, CommissionMember
from tests.conftest import auth_headers, make_user

URL = "/api/v1/members"


def make_commission(db, name, leader=None, members=(), status="active"):
    commission = Commission(id=uuid.uuid4(), name=name, status=status, leader_id=leader.id if leader else None)
    db.add(commission)
    db.commit()
    for member in members:
        db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=member.id))
    db.commit()
    return commission


def named(db, first, last, **kwargs):
    user = make_user(db, **kwargs)
    user.first_name, user.last_name = first, last
    db.commit()
    return user


def names(response):
    return [row["name"] for row in response.json()["data"]["data"]]


@pytest.fixture
def staff(db):
    return make_user(db, role="admin")


# --- who can read ---------------------------------------------------------------------------------


def test_plain_member_cannot_read(client, db):
    member = make_user(db)

    assert client.get(URL, headers=auth_headers(member)).status_code == 403


def test_admin_can_read(client, staff):
    assert client.get(URL, headers=auth_headers(staff)).status_code == 200


@pytest.mark.parametrize("commission_name", ["Secrétariat", "Bureau", "Intégration", "SECRETARIAT", "Bureau élargi"])
def test_secretariat_bureau_and_integration_can_read(client, db, commission_name):
    member = make_user(db)
    make_commission(db, commission_name, members=[member])

    assert client.get(URL, headers=auth_headers(member)).status_code == 200


def test_the_leader_of_an_allowed_commission_can_read(client, db):
    leader = make_user(db)
    make_commission(db, "Intégration", leader=leader)

    assert client.get(URL, headers=auth_headers(leader)).status_code == 200


def test_member_of_another_commission_cannot_read(client, db):
    member = make_user(db)
    make_commission(db, "Communication Digitale", members=[member])

    assert client.get(URL, headers=auth_headers(member)).status_code == 403


def test_membership_of_an_archived_commission_gives_no_access(client, db):
    member = make_user(db)
    make_commission(db, "Secrétariat", members=[member], status="archived")

    assert client.get(URL, headers=auth_headers(member)).status_code == 403


def test_guests_are_refused(client, db):
    guest = make_user(db, role="guest")

    # A guest with no session left is turned away at authentication (401), one with a session by the guest guard (403)
    assert client.get(URL, headers=auth_headers(guest)).status_code in (401, 403)


# --- content ----------------------------------------------------------------------------------------


def test_guests_never_appear_in_the_list(client, db, staff):
    make_user(db, role="guest")
    member = make_user(db)

    rows = client.get(URL, headers=auth_headers(staff)).json()["data"]["data"]

    assert {r["id"] for r in rows} == {str(staff.id), str(member.id)}


def test_list_is_alphabetical_by_last_then_first_name_ignoring_case(client, db, staff):
    staff.first_name, staff.last_name = "Zed", "Zorro"
    db.commit()
    named(db, "bob", "dupont")
    named(db, "Alice", "Dupont")
    named(db, "Carl", "Abel")

    result = names(client.get(URL, headers=auth_headers(staff)))

    assert result == ["Carl Abel", "Alice Dupont", "bob dupont", "Zed Zorro"]


def test_rows_carry_no_contact_details(client, db, staff):
    member = make_user(db)
    member.phone, member.address = "0611223344", "12 rue des Lilas"
    db.commit()

    response = client.get(URL, headers=auth_headers(staff))

    assert "0611223344" not in response.text
    assert "12 rue des Lilas" not in response.text


def test_rows_show_commission_badges_with_leadership(client, db, staff):
    member = make_user(db)
    make_commission(db, "Intégration", members=[member])
    make_commission(db, "Communication", leader=member)
    make_commission(db, "Ancienne", members=[member], status="archived")

    rows = client.get(URL, headers=auth_headers(staff)).json()["data"]["data"]
    row = next(r for r in rows if r["id"] == str(member.id))

    badges = {c["name"]: c["isLeader"] for c in row["commissions"]}
    assert badges == {"Intégration": False, "Communication": True}


def test_a_leader_who_is_also_listed_as_member_has_one_badge(client, db, staff):
    member = make_user(db)
    make_commission(db, "Intégration", leader=member, members=[member])

    row = next(r for r in client.get(URL, headers=auth_headers(staff)).json()["data"]["data"] if r["id"] == str(member.id))

    assert row["commissions"] == [{"id": row["commissions"][0]["id"], "name": "Intégration", "isLeader": True}]


# --- filters ----------------------------------------------------------------------------------------


def test_filter_by_status(client, db, staff):
    named(db, "Ann", "Active")
    named(db, "Sue", "Suspended", status="suspended")

    active = names(client.get(f"{URL}?status=active", headers=auth_headers(staff)))
    suspended = names(client.get(f"{URL}?status=suspended", headers=auth_headers(staff)))

    assert "Sue Suspended" not in active and "Ann Active" in active
    assert suspended == ["Sue Suspended"]


def test_filter_administrators(client, db, staff):
    named(db, "Plain", "Member")
    boss = named(db, "Big", "Boss", role="super_admin")

    result = client.get(f"{URL}?role=admin", headers=auth_headers(staff)).json()["data"]["data"]

    assert {r["id"] for r in result} == {str(staff.id), str(boss.id)}


def test_filter_commission_leaders(client, db, staff):
    leader = named(db, "Lea", "Leader")
    named(db, "Not", "Leader")
    make_commission(db, "Intégration", leader=leader)

    assert names(client.get(f"{URL}?leader=true", headers=auth_headers(staff))) == ["Lea Leader"]


def test_archived_commission_leadership_does_not_count(client, db, staff):
    former = named(db, "Old", "Leader")
    make_commission(db, "Ancienne", leader=former, status="archived")

    assert names(client.get(f"{URL}?leader=true", headers=auth_headers(staff))) == []


def test_search_matches_name_and_email(client, db, staff):
    named(db, "Hélène", "Martin")
    other = named(db, "Paul", "Durand")
    other.email = "paul.special@example.com"
    db.commit()

    assert names(client.get(f"{URL}?search=martin", headers=auth_headers(staff))) == ["Hélène Martin"]
    assert names(client.get(f"{URL}?search=SPECIAL", headers=auth_headers(staff))) == ["Paul Durand"]


def test_filters_combine(client, db, staff):
    leader = named(db, "Lea", "Leader")
    suspended_leader = named(db, "Sam", "Stopped", status="suspended")
    make_commission(db, "A", leader=leader)
    make_commission(db, "B", leader=suspended_leader)

    result = names(client.get(f"{URL}?leader=true&status=suspended", headers=auth_headers(staff)))

    assert result == ["Sam Stopped"]


def test_invalid_filter_values_are_rejected(client, staff):
    assert client.get(f"{URL}?status=weird", headers=auth_headers(staff)).status_code == 422
    assert client.get(f"{URL}?role=weird", headers=auth_headers(staff)).status_code == 422


# --- pagination and stats -------------------------------------------------------------------------


def test_pagination(client, db, staff):
    for i in range(5):
        named(db, "M", f"Name{i}")

    page = client.get(f"{URL}?limit=2&page=2", headers=auth_headers(staff)).json()["data"]

    assert page["total"] == 6  # five members and the admin
    assert page["totalPages"] == 3
    assert len(page["data"]) == 2


def test_stats_count_the_whole_population_not_the_page(client, db, staff):
    named(db, "A", "A")
    named(db, "B", "B", status="suspended")
    leader = named(db, "C", "C")
    make_commission(db, "Intégration", leader=leader)
    make_user(db, role="guest")

    stats = client.get(f"{URL}?limit=1", headers=auth_headers(staff)).json()["data"]["stats"]

    assert stats == {"active": 3, "suspended": 1, "left": 0, "administrators": 1, "commissionLeaders": 1}


# --- timing ----------------------------------------------------------------------------------------


def test_responses_expose_their_duration(client, staff):
    response = client.get(URL, headers=auth_headers(staff))

    assert response.headers["Server-Timing"].startswith("app;dur=")


# --- export ----------------------------------------------------------------------------------------


def read_sheet(response):
    workbook = openpyxl.load_workbook(io.BytesIO(response.content))
    return [list(row) for row in workbook.active.iter_rows(values_only=True)]


def test_export_is_an_excel_file_with_a_header_row(client, db, staff):
    named(db, "Ann", "Abel")

    response = client.get(f"{URL}/export", headers=auth_headers(staff))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment" in response.headers["content-disposition"]
    rows = read_sheet(response)
    assert rows[0] == ["Nom", "Prénom", "E-mail", "Rôle", "Statut", "Commissions", "Membre depuis"]
    assert ["Abel", "Ann"] == rows[1][:2]


def test_export_follows_the_current_filters_and_ignores_pagination(client, db, staff):
    for i in range(12):
        named(db, "M", f"Active{i:02d}")
    named(db, "S", "Suspended", status="suspended")

    rows = read_sheet(client.get(f"{URL}/export?status=suspended", headers=auth_headers(staff)))
    everyone = read_sheet(client.get(f"{URL}/export", headers=auth_headers(staff)))

    assert [r[0] for r in rows[1:]] == ["Suspended"]
    assert len(everyone) == 1 + 14  # header, 12 active, 1 suspended, the admin


def test_export_lists_commissions_and_marks_leaders(client, db, staff):
    member = named(db, "Lea", "Leader")
    make_commission(db, "Intégration", leader=member)
    make_commission(db, "Communication", members=[member])

    rows = read_sheet(client.get(f"{URL}/export?search=leader", headers=auth_headers(staff)))

    assert rows[1][5] == "Communication; Intégration (chef)"


def test_export_has_the_same_access_rules_and_no_contact_details(client, db, staff):
    member = make_user(db)
    member.phone = "0611223344"
    db.commit()

    assert client.get(f"{URL}/export", headers=auth_headers(member)).status_code == 403
    assert "0611223344" not in str(read_sheet(client.get(f"{URL}/export", headers=auth_headers(staff))))


def test_export_never_writes_a_member_name_as_a_formula(client, db, staff):
    """A member who typed =HYPERLINK(...) as their name must not run it in the Secretariat's Excel."""
    named(db, "=1+1", "+cmd")

    response = client.get(f"{URL}/export?search=cmd", headers=auth_headers(staff))

    rows = read_sheet(response)
    assert rows[1][0] == "+cmd"
    assert rows[1][1] == "=1+1"
    sheet_xml = zipfile.ZipFile(io.BytesIO(response.content)).read("xl/worksheets/sheet1.xml").decode()
    assert "<f>" not in sheet_xml
