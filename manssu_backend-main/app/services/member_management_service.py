"""Members list for the "Gestion des membres actifs" page and its Excel export.

Filtering, sorting and pagination happen in the database. Contact details (phone, address) are
deliberately not part of this view."""
import io
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional

from openpyxl import Workbook
from sqlalchemy import func
from sqlalchemy.orm import Query, Session

from app.models.commission import Commission, CommissionMember
from app.models.user import User

ROLE_LABELS = {"member": "Membre", "admin": "Administrateur", "super_admin": "Super administrateur"}
STATUS_LABELS = {"active": "Actif", "suspended": "Suspendu", "left": "Sorti"}
EXPORT_HEADERS = ["Nom", "Prénom", "E-mail", "Rôle", "Statut", "Commissions", "Membre depuis"]
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@dataclass(frozen=True)
class MemberFilters:
    status: Optional[str] = None  # active | suspended | left
    role: Optional[str] = None  # member | admin (admin includes super_admin)
    leader: bool = False  # only leaders of an active commission
    search: Optional[str] = None


class MemberManagementService:
    def __init__(self, db: Session):
        self.db = db

    # --- queries ---------------------------------------------------------------------------------

    def _leader_ids(self):
        return self.db.query(Commission.leader_id).filter(
            Commission.status == "active", Commission.leader_id.isnot(None)
        )

    def _base(self) -> Query:
        """Everybody but guests (not members) and deleted accounts (anonymized, no longer anyone)."""
        return self.db.query(User).filter(User.role != "guest", User.status != "deleted")

    def _filtered(self, filters: MemberFilters) -> Query:
        query = self._base()
        if filters.status:
            query = query.filter(User.status == filters.status)
        if filters.role == "admin":
            query = query.filter(User.role.in_(["admin", "super_admin"]))
        elif filters.role == "member":
            query = query.filter(User.role == "member")
        if filters.leader:
            query = query.filter(User.id.in_(self._leader_ids()))
        if filters.search:
            term = f"%{filters.search.strip().lower()}%"
            query = query.filter(
                func.lower(User.email).like(term)
                | func.lower(User.first_name).like(term)
                | func.lower(User.last_name).like(term)
                | func.lower(User.first_name + " " + User.last_name).like(term)
            )
        return query

    @staticmethod
    def _sorted(query: Query) -> Query:
        return query.order_by(func.lower(User.last_name), func.lower(User.first_name), User.id)

    def commissions_by_user(self, user_ids: List) -> Dict[str, List[dict]]:
        """Commission badges for many users in two queries (no N+1)."""
        badges: Dict[str, Dict[str, dict]] = {str(uid): {} for uid in user_ids}
        if not user_ids:
            return {}

        led = (
            self.db.query(Commission.leader_id, Commission.id, Commission.name)
            .filter(Commission.status == "active", Commission.leader_id.in_(user_ids))
            .all()
        )
        for user_id, commission_id, name in led:
            badges[str(user_id)][str(commission_id)] = {"id": str(commission_id), "name": name, "isLeader": True}

        belonging = (
            self.db.query(CommissionMember.user_id, Commission.id, Commission.name)
            .join(Commission, Commission.id == CommissionMember.commission_id)
            .filter(Commission.status == "active", CommissionMember.user_id.in_(user_ids))
            .all()
        )
        for user_id, commission_id, name in belonging:
            # A leader who is also listed as a member keeps the single, leader badge
            badges[str(user_id)].setdefault(
                str(commission_id), {"id": str(commission_id), "name": name, "isLeader": False}
            )

        return {uid: sorted(by_id.values(), key=lambda c: c["name"]) for uid, by_id in badges.items()}

    def _rows(self, users: List[User]) -> List[dict]:
        commissions = self.commissions_by_user([u.id for u in users])
        return [
            {
                "id": str(u.id),
                "firstName": u.first_name,
                "lastName": u.last_name,
                "name": f"{u.first_name} {u.last_name}".strip(),
                "email": u.email,
                "avatar": u.avatar_url,
                "role": u.role,
                "status": u.status,
                "memberSince": u.member_since.isoformat() if u.member_since else None,
                "commissions": commissions.get(str(u.id), []),
            }
            for u in users
        ]

    # --- public API --------------------------------------------------------------------------------

    def list_members(self, filters: MemberFilters, page: int, limit: int) -> dict:
        query = self._sorted(self._filtered(filters))
        total = query.count()
        users = query.offset((page - 1) * limit).limit(limit).all()
        return {
            "data": self._rows(users),
            "total": total,
            "page": page,
            "limit": limit,
            "totalPages": (total + limit - 1) // limit,
            "stats": self.stats(),
        }

    def stats(self) -> dict:
        """Counts over the whole population (not the current page or filters), for the filter chips."""
        base = self._base()
        return {
            "active": base.filter(User.status == "active").count(),
            "suspended": base.filter(User.status == "suspended").count(),
            "left": base.filter(User.status == "left").count(),
            "administrators": base.filter(User.role.in_(["admin", "super_admin"])).count(),
            "commissionLeaders": base.filter(User.id.in_(self._leader_ids())).count(),
        }

    def export_xlsx(self, filters: MemberFilters) -> bytes:
        """Every member matching the filters (no pagination), as an Excel file."""
        rows = self._rows(self._sorted(self._filtered(filters)).all())

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Membres"
        sheet.append(EXPORT_HEADERS)
        for row in rows:
            commissions = "; ".join(
                f"{c['name']} (chef)" if c["isLeader"] else c["name"] for c in row["commissions"]
            )
            since = row["memberSince"][:10] if row["memberSince"] else ""
            sheet.append(
                [
                    row["lastName"],
                    row["firstName"],
                    row["email"],
                    ROLE_LABELS.get(row["role"], row["role"]),
                    STATUS_LABELS.get(row["status"], row["status"]),
                    commissions,
                    since,
                ]
            )
        self._force_text(sheet)

        buffer = io.BytesIO()
        workbook.save(buffer)
        return buffer.getvalue()

    @staticmethod
    def _force_text(sheet) -> None:
        """openpyxl turns any string starting with '=' into a formula. Member names and emails
        are typed by members, so every cell is written as plain text instead."""
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"

    @staticmethod
    def export_filename() -> str:
        return f"membres-{date.today().isoformat()}.xlsx"
