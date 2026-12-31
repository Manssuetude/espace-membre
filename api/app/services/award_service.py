from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from typing import Optional, List
from datetime import datetime, timedelta

from app.models.award import AwardCategory, AwardNomination, AwardCandidate, AwardVote, AwardWinner, AwardSettings
from app.core.config import settings as app_settings
from app.models.user import User
from app.models.commission import Commission
from app.models.session import Session as SessionModel
from app.schemas.award import (
    NominateRequest,
    NominationStatItem,
    CandidateResponse,
    VoteRequest,
    CategoryResponse,
    PalmaresCategory,
    PalmaresWinner,
    CeremonySessionInfo,
    AwardSettingsResponse,
)
from app.core.exceptions import NotFoundException, BadRequestException, ConflictException
from app.services.bulk_email_service import BulkEmailService


# How long before the vote closes the "last chance to vote" reminder may go out (see send_vote_reminder_if_due).
REMINDER_HOURS_BEFORE_VOTE_END = 30


class AwardService:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _current_categories(self):
        """Categories of the edition in progress: same edition_year as award_settings. Every
        action of the EM (nominations, vote, management, ceremony) works on these only; past
        editions are read in the palmarès (get_palmares)."""
        return self.db.query(AwardCategory).filter(AwardCategory.edition_year == self._get_settings().edition_year)

    def _get_category_or_404(self, category_id: str) -> AwardCategory:
        category = self._current_categories().filter(AwardCategory.id == category_id).first()
        if not category:
            raise NotFoundException("Catégorie introuvable")
        return category

    def _get_settings(self) -> AwardSettings:
        """The award_settings row, written by the EB (EM-026). Until the EB creates it, an unsaved
        row with the defaults: no calendar, so the edition has not started, and nothing is written."""
        settings_row = self.db.query(AwardSettings).filter(AwardSettings.id == 1).first()
        if settings_row is None:
            settings_row = AwardSettings(id=1, edition_year=datetime.utcnow().year, email_mode="off")
        return settings_row

    def _is_nomination_window_open(self, category: AwardCategory, settings: AwardSettings, now: datetime) -> bool:
        """Whether this category still accepts proposals: manually open AND within the global nomination window (if scheduled)."""
        if not category.nominations_open:
            return False
        if settings.nomination_end_at and now >= settings.nomination_end_at:
            return False
        return True

    def _is_nomination_actionable(self, category: AwardCategory, settings: AwardSettings, now: datetime) -> bool:
        """Whether a member can currently propose/withdraw a nomination for this category."""
        if not self._is_nomination_window_open(category, settings, now):
            return False
        if settings.nomination_start_at is None or now < settings.nomination_start_at:
            return False
        return True

    def _is_category_hidden_from_members(self, category: AwardCategory, settings: AwardSettings, now: datetime) -> bool:
        """A category still in the raw nomination phase is hidden from regular members until either the
        teasing phase has started (members then see it as revealed/locked) or the nomination window has
        actively started. If neither has been configured at all, it stays hidden by default."""
        if not category.nominations_open:
            return False
        if settings.teasing_start_at is not None and now >= settings.teasing_start_at:
            return False
        if settings.nomination_start_at is None:
            return True
        return now < settings.nomination_start_at

    def _compute_status(self, category: AwardCategory, settings: AwardSettings, now: datetime) -> str:
        if self._is_nomination_window_open(category, settings, now):
            return "nomination"

        has_candidates = self.db.query(AwardCandidate).filter(AwardCandidate.category_id == category.id).count() > 0
        if not has_candidates:
            return "curation"

        if category.results_published_at:
            return "results_published"

        vote_start = settings.vote_start_at
        vote_end = settings.vote_end_at

        if vote_end and now >= vote_end:
            return "awaiting_ceremony"
        if vote_start and now < vote_start:
            return "vote_scheduled"
        if not vote_start:
            return "vote_scheduled"
        return "vote_open"

    def _compute_edition_phase(self, settings: AwardSettings, now: datetime) -> str:
        """Coarse, display-only phase for the whole edition (header/dashboard/admin timeline).
        The authoritative per-category gating stays in _compute_status / _is_category_hidden_from_members.

        An unset milestone does not force "not_started": a cycle that started before this
        teasing/phase system existed (teasing_start_at left NULL) but already has a
        nomination_start_at in the past must resolve past "teasing", not get stuck before it."""
        if settings.teasing_start_at and now < settings.teasing_start_at:
            return "not_started"
        if not settings.teasing_start_at and not settings.nomination_start_at:
            return "not_started"
        if settings.nomination_start_at and now < settings.nomination_start_at:
            return "teasing"
        if not settings.nomination_start_at:
            return "teasing"
        if settings.nomination_end_at and now < settings.nomination_end_at:
            return "nomination"
        if not settings.nomination_end_at:
            return "nomination"
        if settings.vote_start_at and now < settings.vote_start_at:
            return "selection"
        if not settings.vote_start_at:
            return "selection"
        if settings.vote_end_at and now < settings.vote_end_at:
            return "vote"
        if not settings.vote_end_at:
            return "vote"
        has_published = self._current_categories().filter(AwardCategory.results_published_at.isnot(None)).first() is not None
        return "published" if has_published else "ceremony_pending"

    def _sync_commission_candidates(self) -> None:
        """Commission categories have no member proposals: every active commission is nominated
        automatically. Keeps their shortlist equal to the active commissions until the first vote
        (or published results) freezes it, so commissions created/archived mid-cycle are followed."""
        categories = self._current_categories().filter(
            AwardCategory.target_type == "commission",
            AwardCategory.results_published_at.is_(None),
        ).all()
        if not categories:
            return
        active_ids = {row[0] for row in self.db.query(Commission.id).filter(Commission.status == "active").all()}
        changed = False
        for category in categories:
            if self.db.query(AwardVote.id).filter(AwardVote.category_id == category.id).first():
                continue
            candidates = self.db.query(AwardCandidate).filter(AwardCandidate.category_id == category.id).all()
            existing_ids = set()
            for c in candidates:
                if c.nominated_commission_id in active_ids:
                    existing_ids.add(c.nominated_commission_id)
                else:
                    self.db.delete(c)
                    changed = True
            for commission_id in active_ids - existing_ids:
                self.db.add(AwardCandidate(category_id=category.id, nominated_commission_id=commission_id))
                changed = True
        if changed:
            self.db.commit()

    def _nominee_display(self, user: Optional[User], commission: Optional[Commission]):
        if user:
            return f"{user.first_name} {user.last_name}", user.avatar_url
        if commission:
            return commission.name, None
        return "Inconnu", None

    def _category_to_response(
        self,
        category: AwardCategory,
        user_id: Optional[str] = None,
        edition_phase: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> CategoryResponse:
        settings = self._get_settings()
        now = now or datetime.utcnow()
        status_ = self._compute_status(category, settings, now)
        if edition_phase is None:
            edition_phase = self._compute_edition_phase(settings, now)

        my_nominations: List[NominationStatItem] = []
        if user_id:
            noms = self.db.query(AwardNomination).options(
                joinedload(AwardNomination.nominated_user),
                joinedload(AwardNomination.nominated_commission),
            ).filter(
                AwardNomination.category_id == category.id,
                AwardNomination.proposed_by_user_id == user_id,
            ).all()
            for nom in noms:
                name, avatar = self._nominee_display(nom.nominated_user, nom.nominated_commission)
                my_nominations.append(NominationStatItem(
                    nominatedUserId=str(nom.nominated_user_id) if nom.nominated_user_id else None,
                    nominatedCommissionId=str(nom.nominated_commission_id) if nom.nominated_commission_id else None,
                    name=name,
                    avatarUrl=avatar,
                    count=0,
                    proposedBy=[],
                ))

        my_vote = None
        if user_id:
            vote = self.db.query(AwardVote).filter(
                AwardVote.category_id == category.id,
                AwardVote.voter_user_id == user_id,
            ).first()
            if vote:
                my_vote = str(vote.candidate_id)

        # Teasing: name/icon/description are stripped server-side (not just hidden by the front)
        # for anyone who isn't an organizer, until the category's own reveal date has passed.
        revealed = None
        reveal_at_out = None
        reveal_number = None
        is_new = False
        name_out, description_out, icon_out = category.name, category.description, category.icon
        if edition_phase == "teasing":
            revealed = category.reveal_at is not None and now >= category.reveal_at
            reveal_at_out = category.reveal_at.isoformat() if category.reveal_at else None
            reveal_number = category.order_index + 1
            if revealed:
                is_new = (now - category.reveal_at) < timedelta(hours=48)
            if not revealed:
                name_out, description_out, icon_out = None, None, None

        show_results = status_ == "results_published"
        candidates_query = self.db.query(AwardCandidate).options(
            joinedload(AwardCandidate.nominated_user),
            joinedload(AwardCandidate.nominated_commission),
        ).filter(AwardCandidate.category_id == category.id).all()

        # Members only see the finalists, without scores, once the vote is open: the organizers'
        # view (candidates, counts) is in the Espace Bureau (EM-026).
        finalists_out = None
        if candidates_query and status_ == "vote_open":
            finalists_out = []
            for c in candidates_query:
                name, avatar = self._nominee_display(c.nominated_user, c.nominated_commission)
                finalists_out.append(CandidateResponse(
                    id=str(c.id),
                    nominatedUserId=str(c.nominated_user_id) if c.nominated_user_id else None,
                    nominatedCommissionId=str(c.nominated_commission_id) if c.nominated_commission_id else None,
                    name=name,
                    avatarUrl=avatar,
                    nominationCount=None,
                    votes=None,
                    percentage=None,
                ))

        winners_out = None
        is_co_winner = False
        if show_results:
            winner_rows = self.db.query(AwardWinner).options(
                joinedload(AwardWinner.candidate).joinedload(AwardCandidate.nominated_user),
                joinedload(AwardWinner.candidate).joinedload(AwardCandidate.nominated_commission),
            ).filter(AwardWinner.category_id == category.id).all()
            if winner_rows:
                is_co_winner = len(winner_rows) > 1
                winners_out = []
                for w in winner_rows:
                    name, avatar = self._nominee_display(w.candidate.nominated_user, w.candidate.nominated_commission)
                    winners_out.append(CandidateResponse(
                        id=str(w.candidate.id),
                        nominatedUserId=str(w.candidate.nominated_user_id) if w.candidate.nominated_user_id else None,
                        nominatedCommissionId=str(w.candidate.nominated_commission_id) if w.candidate.nominated_commission_id else None,
                        name=name,
                        avatarUrl=avatar,
                        nominationCount=None,
                        votes=None,
                        percentage=None,
                    ))

        return CategoryResponse(
            id=str(category.id),
            editionYear=category.edition_year,
            name=name_out,
            description=description_out,
            icon=icon_out,
            targetType=category.target_type,
            status=status_,
            nominationsOpen=self._is_nomination_window_open(category, settings, now),
            orderIndex=category.order_index,
            myNominations=my_nominations,
            myVote=my_vote,
            candidates=None,
            finalists=finalists_out,
            winners=winners_out,
            isCoWinner=is_co_winner,
            ceremonyOrder=category.ceremony_order if category.ceremony_order is not None else category.order_index,
            nominationCount=0,
            resultsPublishedAt=category.results_published_at.isoformat() if category.results_published_at else None,
            revealed=revealed,
            revealAt=reveal_at_out,
            revealNumber=reveal_number,
            isNew=is_new,
        )

    # ------------------------------------------------------------------
    # Categories
    # ------------------------------------------------------------------

    def get_categories(self, user_id: Optional[str] = None) -> List[CategoryResponse]:
        self._sync_commission_candidates()
        settings = self._get_settings()
        now = datetime.utcnow()
        edition_phase = self._compute_edition_phase(settings, now)
        categories = self._current_categories().order_by(AwardCategory.order_index, AwardCategory.created_at).all()
        categories = [c for c in categories if not self._is_category_hidden_from_members(c, settings, now)]
        return [
            self._category_to_response(c, user_id=user_id, edition_phase=edition_phase, now=now)
            for c in categories
        ]

    def get_category(self, category_id: str, user_id: Optional[str] = None) -> Optional[CategoryResponse]:
        self._sync_commission_candidates()
        category = self._current_categories().filter(AwardCategory.id == category_id).first()
        if not category:
            return None
        settings = self._get_settings()
        now = datetime.utcnow()
        if self._is_category_hidden_from_members(category, settings, now):
            return None
        return self._category_to_response(category, user_id=user_id, now=now)

    def get_palmares(self) -> List[PalmaresCategory]:
        """Published prizes of every edition, the most recent first, with their year and
        winners (no score). The nominations and the vote only show the edition in progress."""
        categories = (
            self.db.query(AwardCategory)
            .filter(AwardCategory.results_published_at.isnot(None))
            .order_by(
                AwardCategory.edition_year.desc(),
                func.coalesce(AwardCategory.ceremony_order, AwardCategory.order_index),
                AwardCategory.created_at,
            )
            .all()
        )
        return [self._palmares_item(category) for category in categories]

    def _palmares_item(self, category: AwardCategory) -> PalmaresCategory:
        rows = self.db.query(AwardWinner).options(
            joinedload(AwardWinner.candidate).joinedload(AwardCandidate.nominated_user),
            joinedload(AwardWinner.candidate).joinedload(AwardCandidate.nominated_commission),
        ).filter(AwardWinner.category_id == category.id).all()
        winners = []
        for row in rows:
            name, avatar = self._nominee_display(row.candidate.nominated_user, row.candidate.nominated_commission)
            winners.append(PalmaresWinner(id=str(row.candidate.id), name=name, avatarUrl=avatar))
        return PalmaresCategory(
            id=str(category.id),
            editionYear=category.edition_year,
            name=category.name,
            description=category.description,
            icon=category.icon,
            targetType=category.target_type,
            isCoWinner=len(winners) > 1,
            winners=winners,
        )

    # ------------------------------------------------------------------
    # Nomination phase
    # ------------------------------------------------------------------

    def nominate(self, category_id: str, data: NominateRequest, user_id: str) -> CategoryResponse:
        category = self._get_category_or_404(category_id)
        if category.target_type == "commission":
            raise BadRequestException("Toutes les commissions actives sont nominées d'office dans cette catégorie")
        settings = self._get_settings()
        if not self._is_nomination_actionable(category, settings, datetime.utcnow()):
            raise BadRequestException("Les nominations ne sont pas ouvertes pour cette catégorie")

        if not data.nominatedUserId or data.nominatedCommissionId:
            raise BadRequestException("Cette catégorie nomine un membre")
        if str(data.nominatedUserId) == str(user_id):
            raise BadRequestException("Vous ne pouvez pas vous proposer vous-même")
        target = self.db.query(User).filter(User.id == data.nominatedUserId, User.status == "active").first()
        if not target:
            raise BadRequestException("Membre introuvable ou inactif")
        if target.role == "guest":
            raise BadRequestException("Un invité ne peut pas être nominé")

        existing_query = self.db.query(AwardNomination).filter(
            AwardNomination.category_id == category_id,
            AwardNomination.proposed_by_user_id == user_id,
        )
        if data.nominatedUserId:
            existing_query = existing_query.filter(AwardNomination.nominated_user_id == data.nominatedUserId)
        else:
            existing_query = existing_query.filter(AwardNomination.nominated_commission_id == data.nominatedCommissionId)
        if existing_query.first():
            raise ConflictException("Vous avez déjà proposé ce candidat dans cette catégorie")

        self.db.add(AwardNomination(
            category_id=category_id,
            nominated_user_id=data.nominatedUserId,
            nominated_commission_id=data.nominatedCommissionId,
            proposed_by_user_id=user_id,
        ))

        self.db.commit()
        self.db.refresh(category)
        return self._category_to_response(category, user_id=user_id)

    def remove_nomination(self, category_id: str, nominee_id: str, user_id: str) -> CategoryResponse:
        category = self._get_category_or_404(category_id)
        settings = self._get_settings()
        if not self._is_nomination_actionable(category, settings, datetime.utcnow()):
            raise BadRequestException("Les nominations ne sont pas ouvertes pour cette catégorie")

        nomination = self.db.query(AwardNomination).filter(
            AwardNomination.category_id == category_id,
            AwardNomination.proposed_by_user_id == user_id,
        ).filter(
            (AwardNomination.nominated_user_id == nominee_id) | (AwardNomination.nominated_commission_id == nominee_id)
        ).first()
        if not nomination:
            raise NotFoundException("Proposition introuvable")

        self.db.delete(nomination)
        self.db.commit()
        self.db.refresh(category)
        return self._category_to_response(category, user_id=user_id)

    # ------------------------------------------------------------------
    # Vote phase
    # ------------------------------------------------------------------

    def vote(self, category_id: str, data: VoteRequest, user_id: str) -> CategoryResponse:
        category = self._get_category_or_404(category_id)
        settings = self._get_settings()
        status_ = self._compute_status(category, settings, datetime.utcnow())
        if status_ != "vote_open":
            raise BadRequestException("Le vote n'est pas ouvert pour cette catégorie")

        candidate = self.db.query(AwardCandidate).filter(
            AwardCandidate.id == data.candidateId,
            AwardCandidate.category_id == category_id,
        ).first()
        if not candidate:
            raise BadRequestException("Candidat invalide")

        existing = self.db.query(AwardVote).filter(
            AwardVote.category_id == category_id,
            AwardVote.voter_user_id == user_id,
        ).first()
        if existing:
            raise ConflictException("Vous avez déjà voté dans cette catégorie")

        # The vote is the row of award_votes: award_candidates belongs to the EB and its votes
        # column is no longer written nor read (votes are counted on award_votes).
        self.db.add(AwardVote(category_id=category_id, candidate_id=candidate.id, voter_user_id=user_id))
        self.db.commit()
        self.db.refresh(category)
        return self._category_to_response(category, user_id=user_id)

    # ------------------------------------------------------------------
    # Global settings (teasing/nomination/vote windows, edition, ceremony, email mode)
    # ------------------------------------------------------------------

    def get_settings(self) -> AwardSettingsResponse:
        settings_row = self._get_settings()
        ceremony_session = None
        if settings_row.ceremony_session_id:
            session_row = self.db.query(SessionModel).filter(SessionModel.id == settings_row.ceremony_session_id).first()
            if session_row and session_row.date:
                ceremony_session = CeremonySessionInfo(
                    id=str(session_row.id),
                    title=session_row.title,
                    date=session_row.date.isoformat(),
                    startTime=session_row.start_time.isoformat() if session_row.start_time else None,
                    location=session_row.location_address,
                )
        return AwardSettingsResponse(
            editionYear=settings_row.edition_year,
            teasingStartAt=settings_row.teasing_start_at.isoformat() if settings_row.teasing_start_at else None,
            nominationStartAt=settings_row.nomination_start_at.isoformat() if settings_row.nomination_start_at else None,
            nominationEndAt=settings_row.nomination_end_at.isoformat() if settings_row.nomination_end_at else None,
            voteStartAt=settings_row.vote_start_at.isoformat() if settings_row.vote_start_at else None,
            voteEndAt=settings_row.vote_end_at.isoformat() if settings_row.vote_end_at else None,
            ceremonySession=ceremony_session,
            emailMode=settings_row.email_mode,
        )

    # ------------------------------------------------------------------
    # Dashboard card
    # ------------------------------------------------------------------

    def get_dashboard_summary(self, user_id: str) -> Optional[dict]:
        settings = self._get_settings()
        now = datetime.utcnow()
        phase = self._compute_edition_phase(settings, now)
        if phase == "not_started":
            return None

        total_categories = self._current_categories().count()

        if phase == "published":
            latest_pub = self._current_categories().with_entities(func.max(AwardCategory.results_published_at)).scalar()
            if latest_pub and (now - latest_pub) > timedelta(days=30):
                return None
            return {
                "phase": "published",
                "year": settings.edition_year,
                "publishedAt": latest_pub.isoformat() if latest_pub else None,
            }

        if phase == "teasing":
            latest_revealed = self._current_categories().filter(
                AwardCategory.reveal_at.isnot(None), AwardCategory.reveal_at <= now
            ).order_by(AwardCategory.reveal_at.desc()).first()
            return {
                "phase": "teasing",
                "year": settings.edition_year,
                "lastRevealed": {"name": latest_revealed.name, "icon": latest_revealed.icon} if latest_revealed else None,
                "nominationStartAt": settings.nomination_start_at.isoformat() if settings.nomination_start_at else None,
            }

        if phase == "nomination":
            my_count = self.db.query(func.count(func.distinct(AwardNomination.category_id))).filter(
                AwardNomination.proposed_by_user_id == user_id
            ).scalar() or 0
            return {
                "phase": "nomination",
                "year": settings.edition_year,
                "nominationEndAt": settings.nomination_end_at.isoformat() if settings.nomination_end_at else None,
                "nominationCount": my_count,
                "totalCategories": total_categories,
            }

        if phase == "selection":
            return {
                "phase": "selection",
                "year": settings.edition_year,
                "voteStartAt": settings.vote_start_at.isoformat() if settings.vote_start_at else None,
            }

        if phase == "vote":
            my_votes = self.db.query(func.count(AwardVote.id)).filter(AwardVote.voter_user_id == user_id).scalar() or 0
            return {
                "phase": "vote",
                "year": settings.edition_year,
                "voteEndAt": settings.vote_end_at.isoformat() if settings.vote_end_at else None,
                "voteCount": my_votes,
                "totalCategories": total_categories,
            }

        if phase == "ceremony_pending":
            ceremony_session = self.get_settings().ceremonySession
            return {
                "phase": "ceremony_pending",
                "year": settings.edition_year,
                "ceremonySession": ceremony_session.model_dump() if ceremony_session else None,
            }

        return None

    # ------------------------------------------------------------------
    # E-mails (3-position email_mode: off / test / on)
    # ------------------------------------------------------------------

    def _resolve_email_recipients(self, settings: AwardSettings, intended_recipients: List[User]):
        """Applies email_mode to a target recipient list. Returns (recipients, test_mode, test_note)."""
        if settings.email_mode == "off":
            return [], False, ""
        if settings.email_mode == "test":
            super_admins = self.db.query(User).filter(User.status == "active", User.role == "super_admin").all()
            note = f"E-mail de test : en production, il serait envoyé à {len(intended_recipients)} membre(s) actif(s)."
            return super_admins, True, note
        return intended_recipients, False, ""

    def _active_members(self) -> List[User]:
        return self.db.query(User).filter(User.status == "active", User.role != "guest").all()

    def _send_award_phase_email(self, kind: str, settings: AwardSettings) -> dict:
        intended = self._active_members()
        recipients, test_mode, test_note = self._resolve_email_recipients(settings, intended)
        if not recipients:
            return {"sent": 0}

        def compose(email_service, user):
            kwargs = {
                "to_email": user.email,
                "to_name": f"{user.first_name} {user.last_name}",
                "test_mode": test_mode,
                "test_note": test_note,
            }
            if kind == "teasing":
                email_service.send_award_teasing_started_email(**kwargs)
            elif kind == "nominations_open":
                kwargs["nomination_end_date"] = settings.nomination_end_at.strftime("%d/%m/%Y à %Hh%M") if settings.nomination_end_at else None
                email_service.send_award_nominations_open_email(**kwargs)
            elif kind == "vote_open":
                kwargs["vote_end_date"] = settings.vote_end_at.strftime("%d/%m/%Y à %Hh%M") if settings.vote_end_at else None
                email_service.send_award_vote_open_email(**kwargs)

        result = BulkEmailService().send_to_each(f"award_{kind}", recipients, compose)
        return {"sent": result.sent, "mode": settings.email_mode}

    # ------------------------------------------------------------------
    # Cron: teasing/nominations/vote "opened" emails (once) + J-1 vote reminder
    # ------------------------------------------------------------------

    def run_cron_tick(self) -> dict:
        # The EB runs the Awards calendar: its automatic e-mails no longer leave from the EM,
        # unless the switch is on. Nothing is written either (no *_email_sent_at).
        if not app_settings.AWARDS_CRON_EMAILS_ENABLED:
            return {"skipped": "awards cron emails disabled"}
        settings = self._get_settings()
        now = datetime.utcnow()
        results: dict = {}

        if settings.email_mode == "off":
            return {"skipped": "email_mode off"}

        # Each announcement is sent once, and only while its phase is still current: a phase that already
        # ended (e.g. the cron was down) is marked as handled without emailing an outdated announcement.
        def still_current(phase_end: Optional[datetime]) -> bool:
            return phase_end is None or now < phase_end

        if settings.teasing_start_at and now >= settings.teasing_start_at and not settings.teasing_email_sent_at:
            if still_current(settings.nomination_start_at):
                results["teasing"] = self._send_award_phase_email("teasing", settings)
            else:
                results["teasing"] = {"skipped": "phase already over"}
            settings.teasing_email_sent_at = now

        if settings.nomination_start_at and now >= settings.nomination_start_at and not settings.nominations_open_email_sent_at:
            if still_current(settings.nomination_end_at):
                results["nominationsOpen"] = self._send_award_phase_email("nominations_open", settings)
            else:
                results["nominationsOpen"] = {"skipped": "phase already over"}
            settings.nominations_open_email_sent_at = now

        if settings.vote_start_at and now >= settings.vote_start_at and not settings.vote_open_email_sent_at:
            if still_current(settings.vote_end_at):
                results["voteOpen"] = self._send_award_phase_email("vote_open", settings)
            else:
                results["voteOpen"] = {"skipped": "phase already over"}
            settings.vote_open_email_sent_at = now

        self.db.commit()

        results["reminder"] = self.send_vote_reminder_if_due()
        return results

    def send_vote_reminder_if_due(self) -> dict:
        settings = self._get_settings()
        if not settings.vote_end_at:
            return {"sent": False, "reason": "no vote_end_at configured"}

        now = datetime.utcnow()
        # The Vercel cron only runs once a day (08:00 UTC): a strict 24h window would usually be hit only a few
        # hours before the end. 30h makes the reminder go out the day before, ~24-30h ahead of the closing.
        reminder_window_start = settings.vote_end_at - timedelta(hours=REMINDER_HOURS_BEFORE_VOTE_END)

        if now < reminder_window_start or now >= settings.vote_end_at:
            return {"sent": False, "reason": "not in J-1 reminder window"}

        if settings.reminder_sent_at and settings.reminder_sent_at >= reminder_window_start:
            return {"sent": False, "reason": "reminder already sent for this window"}

        categories = self._current_categories().all()
        votable_category_ids = [c.id for c in categories if self._compute_status(c, settings, now) == "vote_open"]
        if not votable_category_ids:
            return {"sent": False, "reason": "no category currently open for voting"}

        total_categories = len(votable_category_ids)
        active_users = self._active_members()

        vote_counts = dict(
            self.db.query(AwardVote.voter_user_id, func.count(func.distinct(AwardVote.category_id)))
            .filter(AwardVote.category_id.in_(votable_category_ids))
            .group_by(AwardVote.voter_user_id)
            .all()
        )

        intended = [u for u in active_users if vote_counts.get(u.id, 0) < total_categories]
        recipients, test_mode, test_note = self._resolve_email_recipients(settings, intended)

        end_date_str = settings.vote_end_at.strftime("%d/%m/%Y à %Hh%M")
        emails_sent = BulkEmailService().send_to_each(
            "award_vote_reminder",
            recipients,
            lambda email_service, user: email_service.send_award_vote_reminder_email(
                to_email=user.email,
                to_name=f"{user.first_name} {user.last_name}",
                vote_end_date=end_date_str,
                test_mode=test_mode,
                test_note=test_note,
            ),
        ).sent

        settings.reminder_sent_at = now
        self.db.commit()

        return {"sent": True, "emailsSent": emails_sent, "totalTargeted": len(intended)}
