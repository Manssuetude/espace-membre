from typing import Optional

from sqlalchemy import and_
from sqlalchemy.orm import Session, joinedload

from app.models.questionnaire import Questionnaire, QuestionnaireQuestion, QuestionnaireResponse
from app.schemas.questionnaire import QuestionnaireDetailResponse
from app.services.questionnaire_member import MemberQuestionnaires, questions_out


class QuestionnaireService(MemberQuestionnaires):
    def __init__(self, db: Session):
        self.db = db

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
