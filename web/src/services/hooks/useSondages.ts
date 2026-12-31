import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { sondagesApi } from "../api/sondages";
import { queryKeys } from "../api/queryKeys";
import { VoteRequest } from "../../types/sondage";
import { toast } from "sonner";

export const useSondages = (params?: { status?: string; page?: number; limit?: number }) => {
  return useQuery({
    queryKey: [...queryKeys.sondages, params],
    queryFn: () => sondagesApi.getSondages(params),
    select: (response) => response.data,
  });
};

export const useVote = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ pollId, data }: { pollId: string; data: VoteRequest }) => sondagesApi.vote(pollId, data),
    onSuccess: (response, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.sondages });
      queryClient.invalidateQueries({ queryKey: queryKeys.sondage(variables.pollId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.sondageResults(variables.pollId) });
      toast.success(response.message || "Vote enregistré avec succès");
    },
    onError: () => {
      toast.error("Erreur lors de l'enregistrement du vote");
    },
  });
};
