"""Deleting a member who belongs to commissions must work (it used to answer 500: the ORM tried to
set a NOT NULL user_id to NULL before the database could cascade the delete)."""
import uuid

from app.models.commission import Commission, CommissionApplication, CommissionMember
from app.models.user import User
from tests.conftest import auth_headers, make_user


def test_an_admin_can_delete_a_member_who_belongs_to_a_commission(client, db):
    admin, member = make_user(db, role="admin"), make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Communication", status="active")
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=member.id))
    db.add(CommissionApplication(id=uuid.uuid4(), commission_id=commission.id, user_id=member.id, reason="Motivé", status="pending"))
    db.commit()

    response = client.delete(f"/api/v1/users/{member.id}", headers=auth_headers(admin))

    assert response.status_code == 200
    assert db.query(User).filter_by(id=member.id).count() == 0
    assert db.query(CommissionMember).count() == 0 and db.query(CommissionApplication).count() == 0
    assert db.query(Commission).count() == 1  # the commission itself stays


def test_deleting_the_leader_of_a_commission_keeps_the_commission(client, db):
    admin, leader = make_user(db, role="admin"), make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Communication", status="active", leader_id=leader.id)
    db.add(commission)
    db.commit()

    response = client.delete(f"/api/v1/users/{leader.id}", headers=auth_headers(admin))

    assert response.status_code == 200
    db.refresh(commission)
    assert commission.leader_id is None
