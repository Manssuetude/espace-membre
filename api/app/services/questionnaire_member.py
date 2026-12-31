"""The member side of the questionnaires (EM-089): what to answer, the history, the answers
and their edit window. QuestionnaireService (the v1 admin, until EM-026) inherits it, so the
routes and the admin views of a response keep calling the same methods.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import and_
from sqlalchemy.orm import Session, joinedload

from app.models.questionnaire import (
    Questionnaire,
    QuestionnaireAnswer,
    QuestionnaireQuestion,
    QuestionnaireResponse,
)
from app.schemas.common import PaginatedResponse
from app.schemas.questionnaire import (
    QuestionAnswerResponse,
    QuestionnaireOptionResponse,
    QuestionnaireQuestionResponse,
    QuestionnaireResponseDetail,
    QuestionnaireSummaryResponse,
    SubmitQuestionnaireAnswersRequest,
)

DEFAULT_EDIT_WINDOW_MINUTES = 1440  # 24 hours


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def question_out(question: QuestionnaireQuestion) -> QuestionnaireQuestionResponse:
    options = [
        QuestionnaireOptionResponse(id=str(opt.id), label=opt.label, value=opt.value, orderIndex=opt.order_index)
        for opt in sorted(question.options, key=lambda x: x.order_index)
    ]
    return QuestionnaireQuestionResponse(
        id=str(question.id),
        question=question.question,
        description=question.description,
        type=question.type,
        required=question.required,
        orderIndex=question.order_index,
        options=options if options else None,
    )


def summary_out(questionnaire: Questionnaire, response) -> QuestionnaireSummaryResponse:
    return QuestionnaireSummaryResponse(
        id=str(questionnaire.id),
        title=questionnaire.title,
        description=questionnaire.description,
        status=questionnaire.status,
        startDate=questionnaire.start_date,
        endDate=questionnaire.end_date,
        editWindowMinutes=questionnaire.edit_window_minutes,
        isAnonymous=questionnaire.is_anonymous,
        createdAt=_iso(questionnaire.created_at),
        updatedAt=_iso(questionnaire.updated_at),
        hasResponse=response is not None,
        isSubmitted=response.status == "submitted" if response else False,
    )


def _page(items, total: int, page: int, limit: int) -> PaginatedResponse:
    return PaginatedResponse(data=items, total=total, page=page, limit=limit, totalPages=(total + limit - 1) // limit)


class MemberQuestionnaires:
    db: Session

    def _build_answer_payload(
        self,
        question: QuestionnaireQuestion,
        stored_answer: Optional[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        """The stored answer for the API: choice questions get their option labels, the other
        types are returned as stored."""
        if not stored_answer:
            return None
        data = dict(stored_answer)
        if question.type == "single_choice":
            option_id = data.get("option_id") or data.get("optionId")
            if not option_id:
                return None
            option = next((opt for opt in question.options if str(opt.id) == str(option_id)), None)
            return {"optionId": str(option_id), "optionLabel": option.label if option else None}
        if question.type == "multiple_choice":
            option_ids = [str(oid) for oid in (data.get("option_ids") or data.get("optionIds") or [])]
            labels = {str(opt.id): opt.label for opt in question.options}
            return {
                "optionIds": option_ids,
                "options": [{"optionId": oid, "optionLabel": labels.get(oid)} for oid in option_ids],
            }
        return data

    def _response_detail(self, response: QuestionnaireResponse) -> QuestionnaireResponseDetail:
        answers = [
            QuestionAnswerResponse(
                questionId=str(answer.question.id),
                type=answer.question.type,
                answer=self._build_answer_payload(question=answer.question, stored_answer=answer.answer),
            )
            for answer in response.answers
        ]
        return QuestionnaireResponseDetail(
            id=str(response.id),
            questionnaireId=str(response.questionnaire_id),
            userId=str(response.user_id),
            status=response.status,
            createdAt=_iso(response.created_at),
            submittedAt=_iso(response.submitted_at),
            editUntil=_iso(response.edit_until),
            answers=answers,
        )

    def _is_questionnaire_active_for_user(self, questionnaire: Questionnaire) -> bool:
        """Visible and answerable by the members: published, between its start and end dates."""
        if questionnaire.status != "published":
            return False
        today = date.today()
        if questionnaire.start_date and questionnaire.start_date > today:
            return False
        return not (questionnaire.end_date and questionnaire.end_date < today)

    def get_unanswered_for_user(
        self, user_id: str, page: int = 1, limit: int = 10
    ) -> PaginatedResponse[QuestionnaireSummaryResponse]:
        """Questionnaires that are active and have no submitted response from this user."""
        everything = self.db.query(Questionnaire).order_by(Questionnaire.created_at.desc()).all()
        active = [q for q in everything if self._is_questionnaire_active_for_user(q)]
        if not active:
            return PaginatedResponse(data=[], total=0, page=page, limit=limit, totalPages=0)
        responses = self.db.query(QuestionnaireResponse).filter(
            and_(QuestionnaireResponse.user_id == user_id,
                 QuestionnaireResponse.questionnaire_id.in_([q.id for q in active]))
        ).all()
        by_questionnaire = {str(r.questionnaire_id): r for r in responses}
        pending = [(q, by_questionnaire.get(str(q.id))) for q in active]
        pending = [(q, r) for q, r in pending if not r or r.status != "submitted"]
        start = (page - 1) * limit
        return _page([summary_out(q, r) for q, r in pending[start:start + limit]], len(pending), page, limit)

    def get_history_for_user(
        self, user_id: str, page: int = 1, limit: int = 10
    ) -> PaginatedResponse[QuestionnaireResponseDetail]:
        """The member's responses (submitted or in progress) with their answers, newest first."""
        query = self.db.query(QuestionnaireResponse).options(
            joinedload(QuestionnaireResponse.answers)
            .joinedload(QuestionnaireAnswer.question)
            .joinedload(QuestionnaireQuestion.options),
            joinedload(QuestionnaireResponse.questionnaire),
        ).filter(QuestionnaireResponse.user_id == user_id).order_by(QuestionnaireResponse.created_at.desc())
        total = query.count()
        responses = query.offset((page - 1) * limit).limit(limit).all()
        return _page([self._response_detail(r) for r in responses], total, page, limit)

    def get_response_detail(self, questionnaire_id: str, user_id: str) -> Optional[QuestionnaireResponseDetail]:
        response = self.db.query(QuestionnaireResponse).options(
            joinedload(QuestionnaireResponse.answers)
            .joinedload(QuestionnaireAnswer.question)
            .joinedload(QuestionnaireQuestion.options)
        ).filter(
            and_(QuestionnaireResponse.questionnaire_id == questionnaire_id, QuestionnaireResponse.user_id == user_id)
        ).first()
        return self._response_detail(response) if response else None

    def get_or_create_response_for_user(self, questionnaire_id: str, user_id: str) -> QuestionnaireResponse:
        response = self.db.query(QuestionnaireResponse).filter(
            and_(QuestionnaireResponse.questionnaire_id == questionnaire_id, QuestionnaireResponse.user_id == user_id)
        ).first()
        if response:
            return response
        response = QuestionnaireResponse(questionnaire_id=questionnaire_id, user_id=user_id, status="in_progress")
        self.db.add(response)
        self.db.flush()
        return response

    def _ensure_can_edit_response(self, questionnaire: Questionnaire, response: QuestionnaireResponse) -> bool:
        """While the questionnaire is active: always before submitting, then within the edit
        window."""
        if not self._is_questionnaire_active_for_user(questionnaire):
            return False
        if response.status != "submitted":
            return True
        if not response.edit_until:
            return False
        return datetime.now(timezone.utc) <= response.edit_until.replace(tzinfo=timezone.utc)

    @staticmethod
    def _answers_are_valid(questions_by_id: Dict, data: SubmitQuestionnaireAnswersRequest) -> bool:
        """Every question belongs to the questionnaire, with its type, and every option to the
        question."""
        for ans in data.answers:
            question = questions_by_id.get(ans.questionId)
            if not question or question.type != ans.type:
                return False
        for ans in data.answers:
            question = questions_by_id[ans.questionId]
            if question.type in ("single_choice", "multiple_choice"):
                option_ids = [ans.answer.optionId] if question.type == "single_choice" else ans.answer.optionIds
                valid_ids = {str(o.id) for o in question.options}
                if not all(oid in valid_ids for oid in option_ids):
                    return False
        return True

    def _save_answers(self, response: QuestionnaireResponse, data: SubmitQuestionnaireAnswersRequest) -> None:
        existing = {
            str(a.question_id): a
            for a in self.db.query(QuestionnaireAnswer).filter(QuestionnaireAnswer.response_id == response.id).all()
        }
        for ans in data.answers:
            payload = ans.answer.model_dump(by_alias=True)
            answer = existing.get(ans.questionId)
            if answer:
                answer.answer = payload
                answer.updated_at = datetime.now(timezone.utc)
            else:
                self.db.add(QuestionnaireAnswer(response_id=response.id, question_id=ans.questionId, answer=payload))

    @staticmethod
    def _set_status(questionnaire: Questionnaire, response: QuestionnaireResponse, submit: bool) -> None:
        """Submitted: first submission date and edit window, set once. Draft: in progress,
        unless already submitted."""
        now = datetime.now(timezone.utc)
        if submit:
            response.status = "submitted"
            if not response.submitted_at:
                response.submitted_at = now
            if not response.edit_until:
                minutes = questionnaire.edit_window_minutes or DEFAULT_EDIT_WINDOW_MINUTES
                response.edit_until = now + timedelta(minutes=minutes)
        elif response.status != "submitted":
            response.status = "in_progress"

    def submit_answers_for_user(
        self, questionnaire_id: str, user_id: str, data: SubmitQuestionnaireAnswersRequest
    ) -> Optional[QuestionnaireResponseDetail]:
        """Save the member's answers, as a draft or submitted. None when refused."""
        questionnaire = self.db.query(Questionnaire).options(
            joinedload(Questionnaire.questions).joinedload(QuestionnaireQuestion.options)
        ).filter(Questionnaire.id == questionnaire_id).first()
        if not questionnaire or not self._is_questionnaire_active_for_user(questionnaire):
            return None
        response = self.get_or_create_response_for_user(questionnaire_id, user_id)
        if not self._ensure_can_edit_response(questionnaire, response):
            return None
        if not self._answers_are_valid({str(q.id): q for q in questionnaire.questions}, data):
            return None
        self._save_answers(response, data)
        self._set_status(questionnaire, response, data.submit)
        self.db.commit()
        self.db.refresh(response)
        return self.get_response_detail(questionnaire_id, user_id)


def questions_out(questionnaire: Questionnaire) -> List[QuestionnaireQuestionResponse]:
    return [question_out(q) for q in sorted(questionnaire.questions, key=lambda x: x.order_index)]
