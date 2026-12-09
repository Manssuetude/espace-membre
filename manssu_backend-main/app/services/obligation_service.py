"""What a member still has to do before using the Espace Membre: the required profile fields and the
required forms. Read by the gate in app.dependencies and by the /obligations endpoints."""
from typing import List

from sqlalchemy.orm import Session

from app.core import required_forms
from app.core.profile import missing_required_fields
from app.models.form_acceptance import FormAcceptance
from app.models.user import User


class ObligationService:
    def __init__(self, db: Session):
        self.db = db

    def pending(self, user: User) -> List[dict]:
        """Everything still to do, profile first. Empty when the account is free to use."""
        pending: List[dict] = []
        missing = missing_required_fields(user)
        if missing:
            pending.append({"type": "profile", "fields": missing})

        # Read through the module, not a copied name: the list of required forms can change at runtime
        forms = required_forms.REQUIRED_FORMS
        if forms:
            accepted = {
                (key, version)
                for key, version in self.db.query(FormAcceptance.form_key, FormAcceptance.version).filter(
                    FormAcceptance.user_id == user.id
                )
            }
            for form in forms:
                if (form.key, form.version) not in accepted:
                    pending.append(
                        {"type": "form", "key": form.key, "label": form.label, "text": form.text, "version": form.version}
                    )
        return pending

    def accept_form(self, user: User, key: str) -> bool:
        """Record that the member accepted the current version of a form. Idempotent.
        False when no such form is required."""
        form = required_forms.get_form(key)
        if form is None:
            return False
        already = (
            self.db.query(FormAcceptance.id)
            .filter(FormAcceptance.user_id == user.id, FormAcceptance.form_key == form.key, FormAcceptance.version == form.version)
            .first()
        )
        if not already:
            self.db.add(FormAcceptance(user_id=user.id, form_key=form.key, version=form.version))
            self.db.commit()
        return True
