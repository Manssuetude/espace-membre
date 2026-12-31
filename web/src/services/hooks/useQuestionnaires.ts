import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { questionnairesApi } from "../api/questionnaires";
import { queryKeys } from "../api/queryKeys";
import {
  QuestionnaireMeResponse,
  QuestionnaireUnansweredListResponse,
  QuestionnaireAnswerPayload,
} from "../../types/questionnaire";
import { toast } from "sonner";
import { getErrorMessage } from "../../utils/errorUtils";

export const useMyUnansweredQuestionnaires = (params?: { page?: number; limit?: number }) => {
  return useQuery({
    queryKey: [...queryKeys.questionnaires, "me", "unanswered", params],
    queryFn: () => questionnairesApi.getMyUnansweredQuestionnaires(params || { page: 1, limit: 10 }),
    select: (response): QuestionnaireUnansweredListResponse => response.data,
  });
};

export const useQuestionnaireForMe = (id: string | undefined) => {
  return useQuery({
    queryKey: id ? [...queryKeys.questionnaires, "me", id] : ["questionnaire", "me", "undefined"],
    queryFn: () => questionnairesApi.getQuestionnaireForMe(id as string),
    enabled: !!id,
    select: (response): QuestionnaireMeResponse => response.data,
  });
};

export const useSaveMyQuestionnaireAnswers = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      questionnaireId,
      data,
    }: {
      questionnaireId: string;
      data: { answers: QuestionnaireAnswerPayload[]; submit: boolean };
    }) => questionnairesApi.saveMyAnswers(questionnaireId, data),
    onSuccess: (response, variables) => {
      // Invalidate unanswered questionnaires list
      queryClient.invalidateQueries({ queryKey: [...queryKeys.questionnaires, "me", "unanswered"] });
      // Invalidate the specific questionnaire for me
      queryClient.invalidateQueries({ queryKey: [...queryKeys.questionnaires, "me", variables.questionnaireId] });
      toast.success(response.message || "Réponses enregistrées avec succès");
    },
    onError: (error) => {
      toast.error(getErrorMessage(error, "Erreur lors de l'enregistrement des réponses"));
    },
  });
};
