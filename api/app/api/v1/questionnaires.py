from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.schemas.questionnaire import (
    SubmitQuestionnaireAnswersRequest,
)
from app.services.questionnaire_service import QuestionnaireService


# Côté membre seulement : la création, la clôture et les résultats sont dans l'Espace Bureau (EM-026).
router = APIRouter()


# --- Member-facing endpoints ---


@router.get("/me/unanswered", response_model=APIResponse)
async def get_my_unanswered_questionnaires(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Get active questionnaires the current user has not yet submitted.
    """
    service = QuestionnaireService(db)
    result = service.get_unanswered_for_user(
        user_id=str(current_user.id), page=page, limit=limit
    )
    return APIResponse(success=True, data=result.model_dump())


@router.get("/me/history", response_model=APIResponse)
async def get_my_questionnaire_history(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Get questionnaires for which the current user has a response (submitted or in_progress),
    including their answers for each questionnaire.
    """
    service = QuestionnaireService(db)
    result = service.get_history_for_user(
        user_id=str(current_user.id), page=page, limit=limit
    )
    return APIResponse(success=True, data=result.model_dump())


@router.get("/{questionnaire_id}/me", response_model=APIResponse)
async def get_my_questionnaire_response(
    questionnaire_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Get questionnaire details plus the current user's answers (if any).
    """
    service = QuestionnaireService(db)
    questionnaire = service.get_questionnaire_by_id(
        questionnaire_id, include_questions=True, current_user_id=str(current_user.id)
    )
    if not questionnaire:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Questionnaire not found"
        )

    response_detail = service.get_response_detail(questionnaire_id, str(current_user.id))

    payload = questionnaire.model_dump()
    payload["response"] = response_detail.model_dump() if response_detail else None

    return APIResponse(success=True, data=payload)


@router.post("/{questionnaire_id}/me/answers", response_model=APIResponse)
async def submit_my_questionnaire_answers(
    questionnaire_id: str,
    data: SubmitQuestionnaireAnswersRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Create or update the current user's answers for a questionnaire.
    - If submit=true, marks the response as submitted and starts the edit window.
    - If submit=false, keeps it as an in-progress draft.
    """
    service = QuestionnaireService(db)
    result = service.submit_answers_for_user(
        questionnaire_id, str(current_user.id), data
    )
    if not result:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot submit answers for this questionnaire",
        )

    return APIResponse(
        success=True,
        data=result.model_dump(),
        message="Réponses enregistrées avec succès",
    )
