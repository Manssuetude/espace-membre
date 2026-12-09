"""Profile photo upload. The file is checked on its content (signature), never on the type the
browser announces, and only PNG, JPEG and WebP are kept: no SVG (script carrier), no GIF."""
import logging
from typing import Optional

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.models.user import User
from app.services.r2_storage_service import R2StorageService

logger = logging.getLogger(__name__)

MAX_AVATAR_BYTES = 2 * 1024 * 1024
STORAGE_FOLDER = "avatars"


class AvatarError(ValueError):
    """The file cannot be used as a profile photo."""


class StorageNotConfigured(Exception):
    """Photos are stored publicly in R2 and no public URL is configured."""


def sniff_image_type(content: bytes) -> Optional[str]:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


class AvatarService:
    def __init__(self, db: Session):
        self.db = db
        self.storage = R2StorageService()

    def set_avatar(self, user: User, upload: UploadFile) -> str:
        head = upload.file.read(16)
        upload.file.seek(0, 2)
        size = upload.file.tell()
        upload.file.seek(0)
        if size == 0:
            raise AvatarError("Le fichier est vide")
        if size > MAX_AVATAR_BYTES:
            raise AvatarError("Photo trop volumineuse (2 Mo au maximum)")
        if sniff_image_type(head) is None:
            raise AvatarError("Format non accepté : utilisez une image PNG, JPEG ou WebP")

        previous = user.avatar_url
        key, _ = self.storage.upload_upload_file(upload, STORAGE_FOLDER, str(user.id))
        url = self.storage.public_url(key)
        if url is None:
            # Not configured: undo the upload rather than leave an unreachable file behind
            self._delete_quietly(key)
            raise StorageNotConfigured()

        user.avatar_url = url
        self.db.commit()
        self._delete_previous(previous)
        return url

    def remove_avatar(self, user: User) -> None:
        previous = user.avatar_url
        user.avatar_url = None
        self.db.commit()
        self._delete_previous(previous)

    def _delete_previous(self, url: Optional[str]) -> None:
        """Delete the old file only when it is one of ours (legacy avatars live on other hosts)."""
        base = (getattr(self.storage, "public_base_url", "") or "").rstrip("/")
        if url and base and url.startswith(base + "/"):
            self._delete_quietly(url[len(base) + 1:])

    def _delete_quietly(self, reference: str) -> None:
        # After the database change: a failed delete only leaves an orphan file, it must not undo the change
        try:
            self.storage.delete_file(reference)
        except Exception:
            logger.error("Could not delete stored avatar %s", reference, exc_info=True)
