"""Governance: who holds the offices of the Bureau, who leads each commission, and the governance documents.

Minutes of Bureau meetings are for the Bureau and the admins; minutes of general assemblies are for every
member. Documents are PDFs, checked on their content, stored in R2."""
import logging
from datetime import date, datetime
from typing import Optional

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.permissions import ADMIN_ROLES, BUREAU, in_commission
from app.models.commission import Commission
from app.models.governance import GovernanceDocument, OfficeHolder
from app.models.user import User
from app.services.audit_service import AuditAction, AuditService
from app.services.r2_storage_service import R2StorageService

logger = logging.getLogger(__name__)

OFFICES = {
    "president": "Président",
    "vice_president": "Vice-Président",
    "secretary": "Secrétaire",
    "treasurer": "Trésorier",
}
DOCUMENT_KINDS = {"bureau_minutes": "Compte rendu de Bureau", "general_assembly": "PV d'assemblée générale"}
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
STORAGE_FOLDER = "governance"


class GovernanceService:
    class UnknownOffice(KeyError):
        pass

    class InvalidHolder(ValueError):
        """The person cannot hold an office (unknown, not an active member)."""

    class InvalidDocument(ValueError):
        """Not a PDF, empty, or too large."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _person(user: Optional[User]) -> Optional[dict]:
        if user is None or user.status != "active":
            return None
        return {"id": str(user.id), "name": f"{user.first_name} {user.last_name}".strip(), "avatar": user.avatar_url}

    # --- the Bureau and the commission leaders --------------------------------------------------------------------

    def overview(self) -> dict:
        holders = {h.office: h for h in self.db.query(OfficeHolder).all()}
        offices = []
        for key, label in OFFICES.items():
            holder = holders.get(key)
            user = self.db.query(User).filter(User.id == holder.user_id).first() if holder and holder.user_id else None
            offices.append(
                {
                    "office": key,
                    "label": label,
                    "holder": self._person(user),
                    "since": holder.since.isoformat() if holder and holder.since else None,
                }
            )
        leaders = []
        for commission in self.db.query(Commission).filter(Commission.status == "active").order_by(Commission.name).all():
            leaders.append(
                {
                    "commissionId": str(commission.id),
                    "commissionName": commission.name,
                    "isClosed": commission.is_closed,
                    "leader": self._person(commission.leader),
                }
            )
        return {"offices": offices, "commissionLeaders": leaders}

    def set_office(self, office: str, user_id: Optional[str], since: Optional[date], actor: User) -> dict:
        """Appoint someone to an office, or empty it (user_id None). Admins only (enforced by the route); traced."""
        if office not in OFFICES:
            raise self.UnknownOffice(office)
        user = None
        if user_id is not None:
            user = self.db.query(User).filter(User.id == user_id).first()
            if user is None or user.status != "active" or user.role == "guest":
                raise self.InvalidHolder("Seul un membre actif peut tenir un poste du Bureau")

        row = self.db.query(OfficeHolder).filter(OfficeHolder.office == office).first()
        before = {"userId": str(row.user_id) if row and row.user_id else None}
        if row is None:
            row = OfficeHolder(office=office)
            self.db.add(row)
        row.user_id = user.id if user else None
        row.since = since if user else None
        row.updated_by = actor.id
        row.updated_at = datetime.utcnow()
        AuditService(self.db).record(
            actor, AuditAction.GOVERNANCE_OFFICE_SET, "office", office, target_label=OFFICES[office],
            before=before, after={"userId": str(user.id) if user else None},
        )
        self.db.commit()
        return next(o for o in self.overview()["offices"] if o["office"] == office)

    # --- documents --------------------------------------------------------------------------------------------------

    def can_manage_documents(self, user: User) -> bool:
        return user.role in ADMIN_ROLES or in_commission(self.db, user, (BUREAU,))

    def _visible_kinds(self, user: User):
        if self.can_manage_documents(user):
            return list(DOCUMENT_KINDS)
        return ["general_assembly"]

    def list_documents(self, user: User, kind: Optional[str], page: int, limit: int) -> dict:
        visible = self._visible_kinds(user)
        query = self.db.query(GovernanceDocument).filter(GovernanceDocument.kind.in_(visible))
        if kind:
            query = query.filter(GovernanceDocument.kind == kind)
        total = query.count()
        rows = (
            query.order_by(GovernanceDocument.document_date.desc(), GovernanceDocument.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
            .all()
        )
        return {
            "data": [self._document(d) for d in rows],
            "total": total,
            "page": page,
            "limit": limit,
            "totalPages": (total + limit - 1) // limit,
        }

    def _document(self, document: GovernanceDocument) -> dict:
        try:
            url = R2StorageService().generate_signed_url(document.file_reference)
        except Exception:
            logger.error("Could not sign the URL of governance document %s", document.id, exc_info=True)
            url = None
        return {
            "id": str(document.id),
            "kind": document.kind,
            "kindLabel": DOCUMENT_KINDS[document.kind],
            "title": document.title,
            "documentDate": document.document_date.isoformat(),
            "size": document.size,
            "url": url,
            "createdAt": document.created_at.isoformat(),
        }

    def add_document(self, actor: User, kind: str, title: str, document_date: date, upload: UploadFile) -> dict:
        head = upload.file.read(8)
        upload.file.seek(0, 2)
        size = upload.file.tell()
        upload.file.seek(0)
        if size == 0:
            raise self.InvalidDocument("Le fichier est vide")
        if size > MAX_DOCUMENT_BYTES:
            raise self.InvalidDocument("Fichier trop volumineux (10 Mo au maximum)")
        if not head.startswith(b"%PDF-"):
            raise self.InvalidDocument("Seuls les PDF sont acceptés")

        reference, stored_size = R2StorageService().upload_upload_file(upload, STORAGE_FOLDER, kind)
        document = GovernanceDocument(
            kind=kind, title=title, document_date=document_date, file_reference=reference,
            size=stored_size, uploaded_by=actor.id,
        )
        self.db.add(document)
        self.db.flush()  # assigns the id used by the audit entry
        AuditService(self.db).record(
            actor, AuditAction.GOVERNANCE_DOCUMENT_ADDED, "governance_document", str(document.id),
            target_label=title, after={"kind": kind, "documentDate": document_date.isoformat()},
        )
        self.db.commit()
        return self._document(document)

    def delete_document(self, document_id: str, actor: User) -> bool:
        document = self.db.query(GovernanceDocument).filter(GovernanceDocument.id == document_id).first()
        if document is None:
            return False
        reference, title, kind = document.file_reference, document.title, document.kind
        self.db.delete(document)
        AuditService(self.db).record(
            actor, AuditAction.GOVERNANCE_DOCUMENT_REMOVED, "governance_document", document_id,
            target_label=title, before={"kind": kind},
        )
        self.db.commit()
        try:
            R2StorageService().delete_file(reference)
        except Exception:
            logger.error("Could not delete governance document file %s", reference, exc_info=True)
        return True
