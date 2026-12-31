"""Access rules shared by the library routes (EM-087)."""
from fastapi import HTTPException, status


def _ensure_library_member(current_user):
    if current_user.role not in ["member", "admin", "super_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Library access is restricted to members",
        )


def _ensure_owner_or_admin(current_user, owner_id: str):
    if current_user.role in ["admin", "super_admin"]:
        return
    if str(current_user.id) != str(owner_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner can modify this book",
        )
