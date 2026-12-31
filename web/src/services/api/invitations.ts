import apiClient from "./client";
import { ApiResponse } from "../../types/api";
import {
  ValidateInviteResponse,
  InvitationRequest,
  CreateInvitationRequestRequest,
  MyInvitationRequest,
} from "../../types/invitation";

// Côté membre et invité seulement : les invitations et la réponse aux demandes sont dans
// l'Espace Bureau (EB-037, EB-112, EM-026).
export const invitationsApi = {
  // GET /api/v1/invites/validate/{code} (public)
  validateInviteCode: async (code: string): Promise<ValidateInviteResponse> => {
    const response = await apiClient.get<ValidateInviteResponse>(`/api/v1/invites/validate/${code}`);
    return response.data;
  },

  // POST /api/v1/invites/requests (membre)
  createInvitationRequest: async (data: CreateInvitationRequestRequest): Promise<ApiResponse<InvitationRequest>> => {
    const response = await apiClient.post<ApiResponse<InvitationRequest>>("/api/v1/invites/requests", data);
    return response.data;
  },

  // GET /api/v1/invites/requests/me (membre, EM-074) : ses demandes, la réponse et la raison d'un refus
  getMyInvitationRequests: async (): Promise<ApiResponse<MyInvitationRequest[]>> => {
    const response = await apiClient.get<ApiResponse<MyInvitationRequest[]>>("/api/v1/invites/requests/me");
    return response.data;
  },
};
