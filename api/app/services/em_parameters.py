"""Settings of the Espace Bureau that the EM reads (EB-015), through bureau.v_parametres_em.

em_api has SELECT on that view only (never on bureau.settings). The view lists the keys the
EM may read; the EB writes their values in its Paramètres screen. The defaults below are the
ones the EB migration records (supabase/migrations/202612302200_parametres_em.sql): they are
used only when the view is not there (local or test database without the EB schemas) or the
key has no value.
"""
import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

DEFAULTS = {
    ("seances", "message_seance_complete"): "Cette séance est complète. Contacte la commission Intégration.",
    ("seances", "message_scan_non_inscrit"): (
        "Tu n'es pas inscrit(e) à cette séance. Va voir l'équipe d'accueil pour enregistrer ta présence. "
        "Pense à t'inscrire avant de venir."
    ),
}


def get_parameter(db: Session, module: str, key: str) -> Any:
    """Value of a setting read by the EM, or its default.

    The query runs in a savepoint: if the view is missing, the caller's transaction goes on.
    """
    default = DEFAULTS.get((module, key))
    try:
        with db.begin_nested():
            value = db.execute(
                text("SELECT value FROM bureau.v_parametres_em WHERE module = :module AND key = :key"),
                {"module": module, "key": key},
            ).scalar()
    except DBAPIError:
        logger.warning("bureau.v_parametres_em unreadable, default used for %s.%s", module, key)
        return default
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    return value
