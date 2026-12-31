import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { sessionsApi } from "../api/sessions";
import { queryKeys } from "../api/queryKeys";
import { toast } from "sonner";

export const useSessions = (params?: {
  status?: string;
  theme?: string;
  search?: string;
  dateFrom?: string;
  dateTo?: string;
  page?: number;
  limit?: number;
}) => {
  return useQuery({
    queryKey: [...queryKeys.sessions, params],
    queryFn: () => sessionsApi.getSessions(params),
    select: (response) => response.data,
  });
};

export const useSession = (id: string) => {
  return useQuery({
    queryKey: queryKeys.session(id),
    queryFn: () => sessionsApi.getSession(id),
    select: (response) => response.data,
    enabled: !!id,
  });
};

export const useRegisterForSession = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (sessionId: string) => sessionsApi.registerForSession(sessionId),
    onSuccess: (response, sessionId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.sessions });
      queryClient.invalidateQueries({ queryKey: queryKeys.session(sessionId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.memberDashboard });
      toast.success(response.message || "Inscription réussie");
    },
    onError: () => {
      toast.error("Erreur lors de l'inscription");
    },
  });
};

export const useUnregisterFromSession = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (sessionId: string) => sessionsApi.unregisterFromSession(sessionId),
    onSuccess: (response, sessionId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.sessions });
      queryClient.invalidateQueries({ queryKey: queryKeys.session(sessionId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.memberDashboard });
      toast.success(response.message || "Désinscription réussie");
    },
    onError: () => {
      toast.error("Erreur lors de la désinscription");
    },
  });
};

export const useRateSession = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ sessionId, data }: { sessionId: string; data: { rating: number; comment?: string } }) =>
      sessionsApi.rateSession(sessionId, data),
    onSuccess: (response, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.session(variables.sessionId) });
      toast.success(response.message || "Note enregistrée avec succès");
    },
    onError: () => {
      // Error toast is handled by API client interceptor
    },
  });
};
