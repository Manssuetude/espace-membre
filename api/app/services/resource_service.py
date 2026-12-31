from sqlalchemy.orm import Session
from sqlalchemy import and_
from typing import Optional
from datetime import datetime, timezone

from app.models.resource import Resource
from app.models.session import Session as SessionModel
from app.schemas.resource import (
    CreateResourceRequest,
    UpdateResourceRequest,
    UpdateResourceStatusRequest,
    ResourceResponse,
    SessionResourceGroupResponse,
)
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache, dashboard_cache
from app.services.resource_publication import DEFAULT_KIND, PUBLISHED_STATUS
from app.services.resource_reads import list_resources, resource_out, resources_by_session

NO_SESSION = "Une ressource est toujours rattachée à une séance."


class ResourceService:
    def __init__(self, db: Session):
        self.db = db
    
    def _invalidate_cache(self):
        """Invalidate all resource-related caches"""
        list_cache.invalidate_pattern("resources_list")
        dashboard_cache.invalidate_pattern("member_dashboard")
        dashboard_cache.invalidate_pattern("admin_dashboard")
    
    def get_resources(self, **filters) -> PaginatedResponse[ResourceResponse]:
        """Resources with filters and pagination. Read without cache (EM-021):
        a published resource is visible at once, on every instance."""
        return list_resources(self.db, **filters)

    def get_pending_resources(self) -> list[ResourceResponse]:
        """Get pending resources (Admin only)"""
        resources = self.db.query(Resource).filter(
            Resource.status == "pending"
        ).order_by(Resource.created_at.desc()).all()
        
        return [self._resource_to_dict(r) for r in resources]
    
    def get_resource_by_id(self, resource_id: str, user_id: Optional[str] = None) -> Optional[ResourceResponse]:
        """Get resource by ID"""
        resource = self.db.query(Resource).filter(Resource.id == resource_id).first()
        if not resource:
            return None
        
        # Check if user is a guest - guests can only access resources from their registered sessions
        if user_id:
            from app.models.user import User
            from app.models.session import SessionRegistration
            from uuid import UUID as UUIDType
            user_uuid = UUIDType(user_id) if isinstance(user_id, str) else user_id
            user = self.db.query(User).filter(User.id == user_uuid).first()
            if user and user.role == "guest":
                # Check if resource belongs to a session the guest is registered for
                if resource.session_id:
                    registration = self.db.query(SessionRegistration).filter(
                        and_(
                            SessionRegistration.session_id == resource.session_id,
                            SessionRegistration.user_id == user_uuid
                        )
                    ).first()
                    if not registration:
                        # Guest is not registered for this session, deny access
                        return None
        
        return self._resource_to_dict(resource)
    
    def create_resource(
        self,
        data: CreateResourceRequest,
        created_by: str,
        file_path: Optional[str] = None,
        file_size: Optional[int] = None,
        status: str = PUBLISHED_STATUS,
        kind: str = DEFAULT_KIND,
    ) -> ResourceResponse:
        """Publish a resource of a session (EM-021): visible at once, no validation. The
        caller has checked the capability (app/services/resource_publication.py)."""
        self._require_session(data.sessionId)
        
        resource = Resource(
            title=data.title,
            description=data.description,
            type=data.type,
            link=data.link,
            folder_description=data.folderDescription,
            category=data.category,
            session_id=data.sessionId,
            file_path=file_path,
            file_size=file_size,
            created_by=created_by,
            status=status,
            kind=kind,
        )
        self.db.add(resource)
        self.db.commit()
        self.db.refresh(resource)
        self._invalidate_cache()
        return self._resource_to_dict(resource)
    
    def create_resource_directly(
        self,
        data: CreateResourceRequest,
        created_by: str,
        file_path: Optional[str] = None,
        file_size: Optional[int] = None,
        status: str = "approved"  # Default to approved for admins
    ) -> ResourceResponse:
        """Create a resource directly (Admin only - bypasses approval, status: approved)"""
        # Validate that session exists
        session = self.db.query(SessionModel).filter(SessionModel.id == data.sessionId).first()
        if not session:
            raise ValueError(f"Session with ID {data.sessionId} not found")
        
        resource = Resource(
            title=data.title,
            description=data.description,
            type=data.type,
            link=data.link,
            folder_description=data.folderDescription,
            category=data.category,
            session_id=data.sessionId,
            file_path=file_path,
            file_size=file_size,
            created_by=created_by,
            status=status,
            reviewed_by=created_by,  # Admin who creates it is the reviewer
            reviewed_at=datetime.now(timezone.utc)  # Auto-approved
        )
        self.db.add(resource)
        self.db.commit()
        self.db.refresh(resource)
        self._invalidate_cache()
        return self._resource_to_dict(resource)
    
    def update_resource(
        self,
        resource_id: str,
        data: UpdateResourceRequest
    ) -> Optional[ResourceResponse]:
        """Update resource"""
        resource = self.db.query(Resource).filter(Resource.id == resource_id).first()
        if not resource:
            return None
        
        if data.title is not None:
            resource.title = data.title
        if data.description is not None:
            resource.description = data.description
        if data.type is not None:
            resource.type = data.type
        if data.link is not None:
            resource.link = data.link
        if data.folderDescription is not None:
            resource.folder_description = data.folderDescription
        if data.category is not None:
            resource.category = data.category
        if data.sessionId is not None:
            self._require_session(data.sessionId)
            resource.session_id = data.sessionId
        
        resource.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(resource)
        self._invalidate_cache()
        return self._resource_to_dict(resource)
    
    def update_resource_status(
        self,
        resource_id: str,
        data: UpdateResourceStatusRequest,
        reviewed_by: str
    ) -> Optional[ResourceResponse]:
        """Update resource status (Admin only - Approve/Reject)"""
        resource = self.db.query(Resource).filter(Resource.id == resource_id).first()
        if not resource:
            return None
        
        resource.status = data.status
        resource.reviewed_at = datetime.now(timezone.utc)
        resource.reviewed_by = reviewed_by
        if data.reviewNotes:
            resource.review_notes = data.reviewNotes
        
        resource.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(resource)
        self._invalidate_cache()
        return self._resource_to_dict(resource)
    
    def delete_resource(self, resource_id: str) -> bool:
        """Delete resource"""
        resource = self.db.query(Resource).filter(Resource.id == resource_id).first()
        if not resource:
            return False
        
        self.db.delete(resource)
        self.db.commit()
        self._invalidate_cache()
        return True
    
    def _require_session(self, session_id: Optional[str]) -> None:
        """A resource is always attached to an existing session (EM-021)."""
        if not session_id or not str(session_id).strip():
            raise ValueError(NO_SESSION)
        try:
            from uuid import UUID as UUIDType
            session_uuid = UUIDType(str(session_id))
        except ValueError:
            raise ValueError(f"Session with ID {session_id} not found")
        if not self.db.query(SessionModel.id).filter(SessionModel.id == session_uuid).first():
            raise ValueError(f"Session with ID {session_id} not found")

    def get_resource_kind(self, resource_id: str) -> Optional[str]:
        """Kind of a resource (session_resource or minutes), None when it does not exist."""
        try:
            from uuid import UUID as UUIDType
            resource_uuid = UUIDType(str(resource_id))
        except ValueError:
            return None
        row = self.db.query(Resource.kind).filter(Resource.id == resource_uuid).first()
        return row.kind if row else None

    def list_themes(self) -> list[str]:
        """Themes of the sessions that have published resources, to browse by theme."""
        rows = (
            self.db.query(SessionModel.theme)
            .join(Resource, Resource.session_id == SessionModel.id)
            .filter(Resource.status == PUBLISHED_STATUS, SessionModel.theme.isnot(None), SessionModel.theme != "")
            .distinct()
            .order_by(SessionModel.theme)
            .all()
        )
        return [row.theme for row in rows]

    def get_resources_grouped_by_session(self, **filters) -> PaginatedResponse[SessionResourceGroupResponse]:
        """Resources grouped by session, filtered by dates, status or theme. No cache (EM-021)."""
        return resources_by_session(self.db, **filters)

    def _resource_to_dict(self, resource: Resource) -> ResourceResponse:
        return resource_out(resource)
