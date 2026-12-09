from typing import Any, Dict, Optional

from pydantic import BaseModel


class AuditLogEntry(BaseModel):
    id: str
    action: str
    actorId: Optional[str] = None
    actorLabel: str
    targetType: str
    targetId: str
    targetLabel: Optional[str] = None
    before: Optional[Dict[str, Any]] = None
    after: Optional[Dict[str, Any]] = None
    createdAt: str
