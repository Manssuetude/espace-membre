import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { awardsApi } from "../api/awards";
import { queryKeys } from "../api/queryKeys";
import { NominateRequest, VoteRequest } from "../../types/award";
import { toast } from "sonner";

// Member side of the Awards only: the organization is in the Espace Bureau (EM-026).
export const useAwardCategories = () => {
  return useQuery({
    queryKey: queryKeys.awardCategories,
    queryFn: () => awardsApi.getCategories(),
    select: (response) => response.data,
    refetchInterval: 60000,
  });
};

// Palmarès of every edition (the nominations and the vote only show the edition in progress).
export const useAwardPalmares = () => {
  return useQuery({
    queryKey: queryKeys.awardPalmares,
    queryFn: () => awardsApi.getPalmares(),
    select: (response) => response.data,
  });
};

export const useAwardSettings = () => {
  return useQuery({
    queryKey: queryKeys.awardSettings,
    queryFn: () => awardsApi.getSettings(),
    select: (response) => response.data,
  });
};

export const useNominate = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ categoryId, data }: { categoryId: string; data: NominateRequest }) =>
      awardsApi.nominate(categoryId, data),
    onSuccess: (response) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.awardCategories });
      toast.success(response.message || "Proposition enregistrée");
    },
  });
};

export const useRemoveNomination = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ categoryId, nomineeId }: { categoryId: string; nomineeId: string }) =>
      awardsApi.removeNomination(categoryId, nomineeId),
    onSuccess: (response) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.awardCategories });
      toast.success(response.message || "Proposition retirée");
    },
  });
};

export const useVoteAward = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ categoryId, data }: { categoryId: string; data: VoteRequest }) => awardsApi.vote(categoryId, data),
    onSuccess: (response) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.awardCategories });
      toast.success(response.message || "Vote enregistré");
    },
  });
};
