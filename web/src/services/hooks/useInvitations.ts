import { useQuery, useMutation, useQueryClient, UseQueryOptions } from "@tanstack/react-query";
import { invitationsApi } from "../api/invitations";
import { queryKeys } from "../api/queryKeys";
import { ValidateInviteResponse, CreateInvitationRequestRequest } from "../../types/invitation";
import { toast } from "sonner";
import { getErrorMessage } from "../../utils/errorUtils";

// Validate invite code query (public)
export const useValidateInvite = (
  code: string,
  options?: Partial<
    Omit<UseQueryOptions<ValidateInviteResponse, Error, ValidateInviteResponse>, "queryKey" | "queryFn">
  >,
) => {
  return useQuery({
    queryKey: queryKeys.validateInvite(code),
    queryFn: () => invitationsApi.validateInviteCode(code),
    enabled: !!code,
    ...options,
  });
};

// The connected member's requests, with the answer of the Bureau (EM-074)
export const useMyInvitationRequests = () => {
  return useQuery({
    queryKey: queryKeys.myInvitationRequests,
    queryFn: () => invitationsApi.getMyInvitationRequests(),
    select: (response) => response.data ?? [],
  });
};

// Create invitation request mutation (member)
export const useCreateInvitationRequest = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CreateInvitationRequestRequest) => invitationsApi.createInvitationRequest(data),
    onSuccess: (response) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.myInvitationRequests });
      toast.success(response.message || "Demande d'invitation créée avec succès. Elle sera examinée par le Bureau.");
    },
    onError: (error) => {
      toast.error(getErrorMessage(error, "Erreur lors de la création de la demande d'invitation"));
    },
  });
};
