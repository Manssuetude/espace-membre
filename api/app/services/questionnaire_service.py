from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session, joinedload
from sqlalchemy import and_

from app.models.questionnaire import (
    Questionnaire,
    QuestionnaireQuestion,
    QuestionnaireOption,
    QuestionnaireResponse,
)
from app.services.bulk_email_service import BulkEmailService
from app.schemas.questionnaire import (
    CreateQuestionnaireRequest,
    UpdateQuestionnaireRequest,
    QuestionnaireSummaryResponse,
    QuestionnaireDetailResponse,
    QuestionnaireResponseSummary,
)
from app.schemas.common import PaginatedResponse
from app.services.questionnaire_member import MemberQuestionnaires, questions_out


class QuestionnaireService(MemberQuestionnaires):
    def __init__(self, db: Session):
        self.db = db

    # --- Admin: questionnaire management ---

    def get_questionnaires(
        self,
        status: Optional[str] = None,
        page: int = 1,
        limit: int = 10,
        current_user_id: Optional[str] = None,
    ) -> PaginatedResponse[QuestionnaireSummaryResponse]:
        query = self.db.query(Questionnaire)

        if status and status != "all":
            query = query.filter(Questionnaire.status == status)

        total = query.count()
        offset = (page - 1) * limit
        questionnaires = (
            query.order_by(Questionnaire.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        # Preload responses for current user if provided
        responses_by_questionnaire = {}
        if current_user_id:
            user_uuid = current_user_id
            responses = (
                self.db.query(QuestionnaireResponse)
                .filter(
                    and_(
                        QuestionnaireResponse.user_id == user_uuid,
                        QuestionnaireResponse.questionnaire_id.in_(
                            [q.id for q in questionnaires]
                        ),
                    )
                )
                .all()
            )
            for resp in responses:
                responses_by_questionnaire[str(resp.questionnaire_id)] = resp

        # Batch calculate total responses (submitted) for all questionnaires
        questionnaire_ids = [q.id for q in questionnaires]
        response_counts = {}
        if questionnaire_ids:
            from sqlalchemy import func
            counts_data = (
                self.db.query(
                    QuestionnaireResponse.questionnaire_id,
                    func.count(QuestionnaireResponse.id).label('count')
                )
                .filter(
                    and_(
                        QuestionnaireResponse.questionnaire_id.in_(questionnaire_ids),
                        QuestionnaireResponse.status == "submitted"
                    )
                )
                .group_by(QuestionnaireResponse.questionnaire_id)
                .all()
            )
            response_counts = {str(q_id): count for q_id, count in counts_data}

        items: List[QuestionnaireSummaryResponse] = []
        for q in questionnaires:
            key = str(q.id)
            user_resp = responses_by_questionnaire.get(key)
            items.append(
                QuestionnaireSummaryResponse(
                    id=str(q.id),
                    title=q.title,
                    description=q.description,
                    status=q.status,
                    startDate=q.start_date,
                    endDate=q.end_date,
                    editWindowMinutes=q.edit_window_minutes,
                    isAnonymous=q.is_anonymous,
                    createdAt=q.created_at.isoformat() if q.created_at else None,
                    updatedAt=q.updated_at.isoformat() if q.updated_at else None,
                    hasResponse=user_resp is not None,
                    isSubmitted=user_resp.status == "submitted" if user_resp else False,
                    totalResponses=response_counts.get(key, 0),
                )
            )

        return PaginatedResponse(
            data=items,
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit,
        )

    def get_questionnaire_by_id(
        self,
        questionnaire_id: str,
        include_questions: bool = True,
        current_user_id: Optional[str] = None,
    ) -> Optional[QuestionnaireDetailResponse]:
        query = self.db.query(Questionnaire)
        if include_questions:
            query = query.options(
                joinedload(Questionnaire.questions).joinedload(QuestionnaireQuestion.options)
            )

        questionnaire = query.filter(Questionnaire.id == questionnaire_id).first()
        if not questionnaire:
            return None

        questions = questions_out(questionnaire) if include_questions and questionnaire.questions else []

        # Determine if current user has a response
        has_response = False
        is_submitted = False
        if current_user_id:
            resp = (
                self.db.query(QuestionnaireResponse)
                .filter(
                    and_(
                        QuestionnaireResponse.user_id == current_user_id,
                        QuestionnaireResponse.questionnaire_id == questionnaire.id,
                    )
                )
                .first()
            )
            if resp:
                has_response = True
                is_submitted = resp.status == "submitted"

        return QuestionnaireDetailResponse(
            id=str(questionnaire.id),
            title=questionnaire.title,
            description=questionnaire.description,
            status=questionnaire.status,
            startDate=questionnaire.start_date,
            endDate=questionnaire.end_date,
            editWindowMinutes=questionnaire.edit_window_minutes,
            isAnonymous=questionnaire.is_anonymous,
            createdAt=questionnaire.created_at.isoformat()
            if questionnaire.created_at
            else None,
            updatedAt=questionnaire.updated_at.isoformat()
            if questionnaire.updated_at
            else None,
            hasResponse=has_response,
            isSubmitted=is_submitted,
            questions=questions,
        )

    def create_questionnaire(
        self, data: CreateQuestionnaireRequest
    ) -> QuestionnaireDetailResponse:
        questionnaire = Questionnaire(
            title=data.title,
            description=data.description,
            start_date=data.startDate,
            end_date=data.endDate,
            edit_window_minutes=data.editWindowMinutes,
            status="draft",
        )
        self.db.add(questionnaire)
        self.db.flush()

        for idx, q in enumerate(data.questions):
            question = QuestionnaireQuestion(
                questionnaire_id=questionnaire.id,
                question=q.question,
                description=q.description,
                type=q.type,
                required=q.required,
                order_index=q.orderIndex,
            )
            self.db.add(question)
            self.db.flush()

            if q.options:
                for opt_idx, opt in enumerate(q.options):
                    option = QuestionnaireOption(
                        question_id=question.id,
                        label=opt.label,
                        value=opt.value,
                        order_index=opt.orderIndex if opt.orderIndex is not None else opt_idx,
                    )
                    self.db.add(option)

        self.db.commit()
        self.db.refresh(questionnaire)

        return self.get_questionnaire_by_id(str(questionnaire.id))

    def update_questionnaire(
        self, questionnaire_id: str, data: UpdateQuestionnaireRequest
    ) -> Optional[QuestionnaireDetailResponse]:
        questionnaire = (
            self.db.query(Questionnaire).filter(Questionnaire.id == questionnaire_id).first()
        )
        if not questionnaire:
            return None

        previous_status = questionnaire.status

        if data.title is not None:
            questionnaire.title = data.title
        if data.description is not None:
            questionnaire.description = data.description
        if data.status is not None:
            questionnaire.status = data.status
        if data.startDate is not None:
            questionnaire.start_date = data.startDate
        if data.endDate is not None:
            questionnaire.end_date = data.endDate
        if data.editWindowMinutes is not None:
            questionnaire.edit_window_minutes = data.editWindowMinutes

        # Only allow structural question updates on draft questionnaires
        if data.questions is not None:
            if questionnaire.status != "draft":
                raise ValueError("Les questions ne peuvent être modifiées que pour les questionnaires en brouillon.")

            # Eager-load existing questions and options
            questionnaire = (
                self.db.query(Questionnaire)
                .options(
                    joinedload(Questionnaire.questions).joinedload(
                        QuestionnaireQuestion.options
                    )
                )
                .filter(Questionnaire.id == questionnaire_id)
                .first()
            )

            existing_questions = {str(q.id): q for q in questionnaire.questions}
            incoming_ids = set()

            # Upsert questions
            for idx, q_data in enumerate(data.questions):
                q_id = q_data.id
                order_index = q_data.orderIndex if q_data.orderIndex is not None else idx

                if q_id and q_id in existing_questions:
                    # Update existing question
                    question = existing_questions[q_id]
                    question.question = q_data.question
                    question.description = q_data.description
                    question.type = q_data.type
                    question.required = q_data.required
                    question.order_index = order_index

                    # Replace options if provided for choice types
                    if q_data.options is not None:
                        # Delete existing options
                        for opt in list(question.options):
                            self.db.delete(opt)
                        self.db.flush()

                        # Recreate options
                        for opt_idx, opt_data in enumerate(q_data.options):
                            option = QuestionnaireOption(
                                question_id=question.id,
                                label=opt_data.label,
                                value=opt_data.value,
                                order_index=opt_data.orderIndex
                                if opt_data.orderIndex is not None
                                else opt_idx,
                            )
                            self.db.add(option)

                else:
                    # New question
                    question = QuestionnaireQuestion(
                        questionnaire_id=questionnaire.id,
                        question=q_data.question,
                        description=q_data.description,
                        type=q_data.type,
                        required=q_data.required,
                        order_index=order_index,
                    )
                    self.db.add(question)
                    self.db.flush()

                    if q_data.options:
                        for opt_idx, opt_data in enumerate(q_data.options):
                            option = QuestionnaireOption(
                                question_id=question.id,
                                label=opt_data.label,
                                value=opt_data.value,
                                order_index=opt_data.orderIndex
                                if opt_data.orderIndex is not None
                                else opt_idx,
                            )
                            self.db.add(option)

                if q_id:
                    incoming_ids.add(q_id)

            # Delete questions that are no longer in the list
            for q_id, question in existing_questions.items():
                if q_id not in incoming_ids:
                    self.db.delete(question)

        questionnaire.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(questionnaire)

        # If questionnaire was just published, notify all active members
        if previous_status != "published" and questionnaire.status == "published":
            from app.models.user import User

            end_date_str = None
            if questionnaire.end_date:
                end_date_str = questionnaire.end_date.strftime("%d/%m/%Y")

            active_users = self.db.query(User).filter(
                User.status == "active",
                User.role != "guest"
            ).all()
            BulkEmailService().send_to_each(
                "questionnaire_published",
                active_users,
                lambda mail, user: mail.send_questionnaire_published_email(
                    to_email=user.email,
                    to_name=f"{user.first_name} {user.last_name}".strip() or user.email,
                    questionnaire_title=questionnaire.title,
                    end_date=end_date_str,
                ),
            )

        return self.get_questionnaire_by_id(str(questionnaire.id))

    def delete_questionnaire(self, questionnaire_id: str) -> bool:
        questionnaire = (
            self.db.query(Questionnaire).filter(Questionnaire.id == questionnaire_id).first()
        )
        if not questionnaire:
            return False

        self.db.delete(questionnaire)
        self.db.commit()
        return True

    # --- Member: listing and answering ---

    # --- Admin: view responses ---

    def get_responses_for_questionnaire(
        self,
        questionnaire_id: str,
        page: int = 1,
        limit: int = 10,
    ) -> PaginatedResponse[QuestionnaireResponseSummary]:
        query = (
            self.db.query(QuestionnaireResponse)
            .filter(QuestionnaireResponse.questionnaire_id == questionnaire_id)
            .order_by(QuestionnaireResponse.created_at.desc())
        )

        total = query.count()
        offset = (page - 1) * limit
        responses = query.offset(offset).limit(limit).all()

        items: List[QuestionnaireResponseSummary] = []
        for r in responses:
            items.append(
                QuestionnaireResponseSummary(
                    id=str(r.id),
                    questionnaireId=str(r.questionnaire_id),
                    userId=str(r.user_id),
                    status=r.status,
                    createdAt=r.created_at.isoformat() if r.created_at else None,
                    submittedAt=r.submitted_at.isoformat()
                    if r.submitted_at
                    else None,
                    editUntil=r.edit_until.isoformat() if r.edit_until else None,
                )
            )

        return PaginatedResponse(
            data=items,
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit,
        )


