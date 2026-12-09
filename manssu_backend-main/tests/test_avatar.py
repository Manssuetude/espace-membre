"""EM-064 (API): a real profile photo upload, validated on its content, stored in R2."""
import io

import pytest

from app.core.config import settings
from app.services import avatar_service as module
from tests.conftest import auth_headers, make_user

URL = "/api/v1/users/me/avatar"
PUBLIC = "https://cdn.example.com"

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 40
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 30


class FakeStorage:
    uploaded: list = []
    deleted: list = []
    public_base_url = PUBLIC

    def upload_upload_file(self, file, folder, owner_id):
        file.file.seek(0, 2)
        size = file.file.tell()
        file.file.seek(0)
        key = f"{folder}/{owner_id}/{file.filename}"
        FakeStorage.uploaded.append(key)
        return key, size

    def public_url(self, key):
        return f"{PUBLIC}/{key}"

    def delete_file(self, reference):
        FakeStorage.deleted.append(reference)


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    FakeStorage.uploaded, FakeStorage.deleted = [], []
    monkeypatch.setattr(module, "R2StorageService", FakeStorage)


def send(client, user, content=PNG, name="me.png", content_type="image/png"):
    return client.post(URL, files={"file": (name, io.BytesIO(content), content_type)}, headers=auth_headers(user))


@pytest.mark.parametrize("content,name,content_type", [(PNG, "a.png", "image/png"), (JPEG, "a.jpg", "image/jpeg"), (WEBP, "a.webp", "image/webp")])
def test_png_jpeg_and_webp_are_accepted(client, db, content, name, content_type):
    member = make_user(db)

    response = send(client, member, content, name, content_type)

    assert response.status_code == 200, response.text
    url = response.json()["data"]["avatar"]
    assert url == f"{PUBLIC}/avatars/{member.id}/{name}"
    db.refresh(member)
    assert member.avatar_url == url
    assert client.get("/api/v1/users/me", headers=auth_headers(member)).json()["data"]["avatar"] == url


@pytest.mark.parametrize(
    "content,name,content_type",
    [
        (b"just some text pretending to be a picture", "fake.png", "image/png"),
        (b"<svg xmlns='http://www.w3.org/2000/svg' onload='alert(1)'/>", "x.svg", "image/svg+xml"),
        (b"GIF89a" + b"\x00" * 30, "x.gif", "image/gif"),
        (b"MZ" + b"\x00" * 60, "x.exe", "image/png"),
        (b"", "empty.png", "image/png"),
    ],
)
def test_files_that_are_not_png_jpeg_or_webp_are_refused_whatever_they_claim(client, db, content, name, content_type):
    member = make_user(db)

    response = send(client, member, content, name, content_type)

    assert response.status_code == 422
    assert FakeStorage.uploaded == []
    db.refresh(member)
    assert member.avatar_url is None


def test_oversized_photos_are_refused(client, db):
    assert send(client, make_user(db), PNG + b"\x00" * (2 * 1024 * 1024)).status_code == 422
    assert FakeStorage.uploaded == []


def test_replacing_the_photo_removes_the_previous_stored_file(client, db):
    member = make_user(db)
    send(client, member, PNG, "first.png")

    send(client, member, JPEG, "second.jpg", "image/jpeg")

    assert FakeStorage.deleted == [f"avatars/{member.id}/first.png"]
    db.refresh(member)
    assert member.avatar_url.endswith("second.jpg")


def test_a_legacy_avatar_outside_r2_is_never_deleted(client, db):
    member = make_user(db)
    member.avatar_url = "https://storage.googleapis.com/uxpilot-auth.appspot.com/avatars/old.png"
    db.commit()

    send(client, member)

    assert FakeStorage.deleted == []


def test_removing_the_photo(client, db):
    member = make_user(db)
    send(client, member)

    response = client.delete(URL, headers=auth_headers(member))

    assert response.status_code == 200
    assert FakeStorage.deleted == [f"avatars/{member.id}/me.png"]
    db.refresh(member)
    assert member.avatar_url is None


def test_removing_when_there_is_none_is_harmless(client, db):
    assert client.delete(URL, headers=auth_headers(make_user(db))).status_code == 200
    assert FakeStorage.deleted == []


def test_anonymous_cannot_upload(client):
    response = client.post(URL, files={"file": ("a.png", io.BytesIO(PNG), "image/png")})

    assert response.status_code in (401, 403)


def test_without_a_public_storage_url_the_upload_says_so(client, db, monkeypatch):
    class NoPublic(FakeStorage):
        def public_url(self, key):
            return None

    monkeypatch.setattr(module, "R2StorageService", NoPublic)

    response = send(client, make_user(db))

    assert response.status_code == 503
