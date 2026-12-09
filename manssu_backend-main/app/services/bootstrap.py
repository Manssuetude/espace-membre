"""One-off data the application expects to exist."""
from sqlalchemy.orm import Session

from app.core.permissions import BUREAU, normalize
from app.models.commission import Commission

BUREAU_NAME = "Bureau"
BUREAU_DESCRIPTION = "Le Bureau de l'association : président, vice-président, secrétaire et trésorier."


def ensure_bureau_commission(db: Session) -> Commission:
    """Create the closed Bureau commission when none exists, and return it. Idempotent: an existing
    Bureau (whatever its exact name) is kept, and only closed if it was not."""
    for commission in db.query(Commission).all():
        if normalize(commission.name).startswith(BUREAU):
            if not commission.is_closed:
                commission.is_closed = True
                db.commit()
            return commission
    commission = Commission(name=BUREAU_NAME, description=BUREAU_DESCRIPTION, status="active", is_closed=True)
    db.add(commission)
    db.commit()
    db.refresh(commission)
    return commission
