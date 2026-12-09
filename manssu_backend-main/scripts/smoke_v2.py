"""End to end smoke test of the v2 rules against a real server and a real (non production) database.

    python scripts/smoke_v2.py

Starts its own uvicorn, creates two throwaway members and one login code directly in the database,
walks through login, the blocked profile, the directory, the calendar link, logout and account deletion,
then removes what it created. It refuses to run when ENVIRONMENT=production. Run it on the preprod
database after deploying, with the same .env the server uses."""
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta

import requests

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8011
BASE = f"http://127.0.0.1:{PORT}/api/v1"
os.chdir(BACKEND)
sys.path.insert(0, BACKEND)

import app.main  # noqa: E402,F401  (registers every model)
from app.core.config import settings  # noqa: E402
from app.core.security import hash_otp  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models.otp import OTP  # noqa: E402
from app.models.user import User  # noqa: E402

if settings.ENVIRONMENT == "production":
    sys.exit("Refusing to run the smoke test against the production database")

server = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)],
    cwd=BACKEND, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
results = []


def check(label, condition, extra=""):
    results.append((label, bool(condition)))
    print(("PASS " if condition else "FAIL ") + label + (f"  {extra}" if extra else ""))


def new_member(db, first):
    email = f"smoke-{uuid.uuid4().hex[:8]}@example.com"
    user = User(id=uuid.uuid4(), email=email, first_name=first, last_name="Smoke", role="member", status="active")
    db.add(user)
    db.commit()
    return user


def login_code(db, user, code):
    db.add(OTP(email=user.email, code=hash_otp(user.email, code), expires_at=datetime.utcnow() + timedelta(minutes=10)))
    db.commit()


db = None
try:
    for _ in range(40):
        try:
            if requests.get(f"http://127.0.0.1:{PORT}/health", timeout=1).status_code == 200:
                break
        except requests.RequestException:
            time.sleep(0.5)

    db = SessionLocal()
    user = new_member(db, "Camille")
    login_code(db, user, "123456")

    # 1. login with a real code
    wrong = requests.post(f"{BASE}/auth/verify-otp", json={"email": user.email, "otp": "000000"})
    check("wrong code refused", wrong.status_code == 401)
    login = requests.post(f"{BASE}/auth/verify-otp", json={"email": user.email, "otp": "123456"})
    check("right code logs in", login.status_code == 200, str(login.status_code))
    token = login.json()["data"]["accessToken"]
    h = {"Authorization": f"Bearer {token}"}
    check("security headers present", login.headers.get("x-frame-options") == "DENY" and "content-security-policy" in login.headers)

    # 2. blocked until the profile and the form are done
    blocked = requests.get(f"{BASE}/sessions", headers=h)
    check("blocked while the profile is incomplete", blocked.status_code == 403 and blocked.json()["detail"]["code"] == "OBLIGATIONS_PENDING")
    check("own profile reachable while blocked", requests.get(f"{BASE}/users/me", headers=h).status_code == 200)
    fill = requests.patch(
        f"{BASE}/users/me", headers=h,
        json={"phone": "0611223344", "dateOfBirth": "1990-05-17", "emergencyContactName": "Marie Durand", "emergencyContactPhone": "0699887766",
              "jobTitle": "Architecte", "skills": ["Droit", "Photographie"], "fieldVisibility": {"phone": "members"}},
    )
    check("profile saved", fill.status_code == 200, str(fill.status_code))
    check("still blocked until the image rights form is accepted", requests.get(f"{BASE}/sessions", headers=h).status_code == 403)
    check("form accepted", requests.post(f"{BASE}/obligations/forms/image_rights/accept", headers=h).status_code == 200)
    check("account open", requests.get(f"{BASE}/sessions", headers=h).status_code == 200)

    # 3. what the rest of the API gives this member
    card = requests.get(f"{BASE}/directory/{user.id}", headers=h).json()["data"]
    check("directory card shows the opened phone and the emergency contact to its owner", card.get("phone") == "0611223344" and "emergencyContact" in card)
    check("notification preferences listed", len(requests.get(f"{BASE}/notifications/preferences", headers=h).json()["data"]) >= 9)
    export = requests.get(f"{BASE}/users/me/export", headers=h)
    check("personal data export is a JSON download", export.status_code == 200 and "attachment" in export.headers["content-disposition"] and "password_hash" not in export.text)
    check("admin audit trail closed to a member", requests.get(f"{BASE}/audit-log", headers=h).status_code == 403)
    check("members management closed to a member", requests.get(f"{BASE}/members", headers=h).status_code == 403)

    # 4. private calendar link, used without any login
    link = requests.get(f"{BASE}/calendar/subscription", headers=h).json()["data"]["url"]
    link = link.replace("http://127.0.0.1:8011", f"http://127.0.0.1:{PORT}")
    feed = requests.get(link)
    check("calendar feed served to a calendar app", feed.status_code == 200 and feed.text.startswith("BEGIN:VCALENDAR") and "text/calendar" in feed.headers["content-type"])
    rotated = requests.post(f"{BASE}/calendar/subscription/rotate", headers=h).json()["data"]["url"]
    check("rotating kills the old calendar link", requests.get(link).status_code == 404 and rotated != link)

    # 5. the cron is closed without its secret
    check("cron closed without the secret", requests.get(f"{BASE}/cron/tick").status_code == 401)

    # 6. real logout
    check("logout", requests.post(f"{BASE}/auth/logout", headers=h).status_code == 200)
    check("the token is dead after logout", requests.get(f"{BASE}/auth/me", headers=h).status_code == 401)

    # 7. right to be forgotten, on a throwaway second account
    other = new_member(db, "Jetable")
    login_code(db, other, "654321")
    token2 = requests.post(f"{BASE}/auth/verify-otp", json={"email": other.email, "otp": "654321"}).json()["data"]["accessToken"]
    h2 = {"Authorization": f"Bearer {token2}"}
    email2 = other.email
    check("deleting needs the person to retype their email", requests.post(f"{BASE}/users/me/delete", headers=h2, json={"email": "nobody@example.com"}).status_code == 422)
    check("account deleted by anonymization", requests.post(f"{BASE}/users/me/delete", headers=h2, json={"email": email2}).status_code == 200)
    check("deleted account is locked", requests.get(f"{BASE}/auth/me", headers=h2).status_code == 401)
    db.expire_all()
    erased = db.query(User).filter(User.id == other.id).one()
    check("identity erased, row kept", erased.email != email2 and erased.first_name == "Ancien")

    db.query(User).filter(User.id.in_([user.id, other.id])).delete(synchronize_session=False)
    db.commit()
finally:
    if db is not None:
        db.close()
    server.terminate()

failed = [label for label, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
sys.exit(1 if failed else 0)
