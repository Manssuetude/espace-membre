from sqlalchemy.orm import Session
from sqlalchemy import and_
from typing import Optional
from datetime import datetime, date
import logging

from app.models.theme import Theme, ThemeProposalWindow
from app.models.session import Session as SessionModel
from app.schemas.theme import CreateThemeRequest, ThemeResponse, ThemeWindowStatusResponse
from app.schemas.common import PaginatedResponse
from app.schemas.user import UserSummary
from app.core.cache import list_cache, dashboard_cache

logger = logging.getLogger(__name__)


class ThemeService:
    def __init__(self, db: Session):
        self.db = db
    
    def _invalidate_cache(self):
        """Invalidate all theme-related caches"""
        list_cache.invalidate_pattern("themes_list")
        dashboard_cache.invalidate_pattern("admin_dashboard")
    
    def get_window_status(self, user_id: Optional[str] = None) -> ThemeWindowStatusResponse:
        """
        Get current theme proposal window status.
        
        Args:
            user_id: Optional user ID to include their proposals for the active window
        
        Returns:
            ThemeWindowStatusResponse with window status and user's proposals (if user_id provided)
        """
        now = datetime.utcnow()
        
        # Find active window
        window = self.db.query(ThemeProposalWindow).filter(
            and_(
                ThemeProposalWindow.is_active == True,
                ThemeProposalWindow.start_date <= now,
                ThemeProposalWindow.end_date >= now
            )
        ).first()
        
        # Get user's proposals for the active window if user_id provided
        user_proposals = None
        if user_id and window:
            user_themes = self.db.query(Theme).filter(
                and_(
                    Theme.submitted_by == user_id,
                    Theme.window_id == window.id
                )
            ).order_by(Theme.submitted_at.desc()).all()
            user_proposals = [self._theme_to_dict(t) for t in user_themes]
        
        if window:
            days_remaining = (window.end_date - now).days
            return ThemeWindowStatusResponse(
                isOpen=True,
                startDate=window.start_date.isoformat(),
                endDate=window.end_date.isoformat(),
                daysRemaining=days_remaining,
                nextOpeningDate=None,
                userProposals=user_proposals
            )
        else:
            # Check for future window
            future_window = self.db.query(ThemeProposalWindow).filter(
                ThemeProposalWindow.start_date > now
            ).order_by(ThemeProposalWindow.start_date).first()
            
            return ThemeWindowStatusResponse(
                isOpen=False,
                startDate=None,
                endDate=None,
                daysRemaining=None,
                nextOpeningDate=future_window.start_date.isoformat() if future_window else None,
                userProposals=user_proposals
            )
    
    def get_themes(
        self,
        status: Optional[str] = None,
        page: int = 1,
        limit: int = 10
    ) -> PaginatedResponse[ThemeResponse]:
        """Get all themes with filtering"""
        # Check cache
        cache_key = f"themes_list_status:{status or 'all'}_page:{page}_limit:{limit}"
        cached_data = list_cache.get(cache_key)
        if cached_data is not None:
            return cached_data
        
        query = self.db.query(Theme)
        
        if status and status != "all":
            query = query.filter(Theme.status == status)
        
        total = query.count()
        offset = (page - 1) * limit
        themes = query.order_by(Theme.created_at.desc()).offset(offset).limit(limit).all()
        
        result = PaginatedResponse(
            data=[self._theme_to_dict(t) for t in themes],
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit
        )
        
        # Cache the result
        list_cache.set(cache_key, result)
        return result
    
    def get_theme_by_id(self, theme_id: str) -> Optional[ThemeResponse]:
        """Get theme by ID"""
        theme = self.db.query(Theme).filter(Theme.id == theme_id).first()
        if not theme:
            return None
        return self._theme_to_dict(theme)
    
    def create_theme(self, data: CreateThemeRequest, user_id: str) -> Optional[ThemeResponse]:
        """
        Create a theme proposal (Member - only when window is open).
        
        Business Logic:
        - Check if window is open
        - Check proposal limit (e.g., 2 per window)
        - Create theme with pending status
        """
        # Check if window is open
        window_status = self.get_window_status()
        if not window_status.isOpen:
            return None  # Window is closed
        
        # Get active window
        now = datetime.utcnow()
        window = self.db.query(ThemeProposalWindow).filter(
            and_(
                ThemeProposalWindow.is_active == True,
                ThemeProposalWindow.start_date <= now,
                ThemeProposalWindow.end_date >= now
            )
        ).first()
        
        if not window:
            return None
        
        # Check proposal limit (max 2 per user per window)
        existing_count = self.db.query(Theme).filter(
            and_(
                Theme.submitted_by == user_id,
                Theme.window_id == window.id
            )
        ).count()
        
        if existing_count >= 2:
            return None  # Limit reached
        
        # Create theme
        theme = Theme(
            title=data.title,
            description=data.description,
            category=data.category,
            status="pending",
            submitted_by=user_id,
            window_id=window.id
        )
        self.db.add(theme)
        self.db.commit()
        self._invalidate_cache()
        self.db.refresh(theme)
        
        return self._theme_to_dict(theme)
    
    def _theme_to_dict(self, theme: Theme) -> ThemeResponse:
        """Convert Theme model to ThemeResponse"""
        submitted_by = None
        if theme.submitted_by_user:
            submitted_by = UserSummary(
                id=str(theme.submitted_by_user.id),
                name=f"{theme.submitted_by_user.first_name} {theme.submitted_by_user.last_name}",
                avatar=theme.submitted_by_user.avatar_url
            )
        
        # Calculate session statistics dynamically from sessions table
        # Match by theme title (sessions store theme as string)
        sessions = self.db.query(SessionModel).filter(
            SessionModel.theme == theme.title
        ).all()
        
        session_count = len(sessions)
        next_session_date = None
        last_session_date = None
        
        if sessions:
            # Get all session dates
            session_dates = [s.date for s in sessions if s.date is not None]
            
            if session_dates:
                today = date.today()
                
                # Separate past and future dates
                past_dates = [d for d in session_dates if d < today]
                future_dates = [d for d in session_dates if d >= today]
                
                # Last session date (most recent past date only)
                if past_dates:
                    past_dates.sort()
                    last_session_date = past_dates[-1]
                
                # Next session date (earliest future date)
                if future_dates:
                    future_dates.sort()
                    next_session_date = future_dates[0]
        
        return ThemeResponse(
            id=str(theme.id),
            title=theme.title,
            description=theme.description,
            category=theme.category,
            status=theme.status,
            submittedBy=submitted_by,
            submittedAt=theme.submitted_at.isoformat() if theme.submitted_at else None,
            reviewedAt=theme.reviewed_at.isoformat() if theme.reviewed_at else None,
            reviewedBy=str(theme.reviewed_by) if theme.reviewed_by else None,
            reviewNotes=theme.review_notes,
            sessionCount=session_count,
            nextSessionDate=next_session_date.isoformat() if next_session_date else None,
            lastSessionDate=last_session_date.isoformat() if last_session_date else None,
            likes=theme.likes,
            createdAt=theme.created_at.isoformat() if theme.created_at else None,
            updatedAt=theme.updated_at.isoformat() if theme.updated_at else None
        )
    
