"""Create the closed Bureau commission if it does not exist (EM-134). Safe to run more than once.

    python scripts/ensure_bureau_commission.py

Uses the database configured in .env (ENVIRONMENT decides which one): run it deliberately, on the
environment you mean."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.services.bootstrap import ensure_bureau_commission  # noqa: E402


def main() -> None:
    db = SessionLocal()
    try:
        commission = ensure_bureau_commission(db)
        print(f"Bureau commission ready: {commission.id} (closed={commission.is_closed})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
