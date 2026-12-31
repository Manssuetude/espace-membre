import apiClient from "./client";
import { ApiResponse } from "../../types/api";
import { AwardCategory, AwardSettings, NominateRequest, VoteRequest, PalmaresCategory } from "../../types/award";

// Member side of the Awards only: the organization is in the Espace Bureau (EM-026).
export const awardsApi = {
  getCategories: async (): Promise<ApiResponse<AwardCategory[]>> => {
    const response = await apiClient.get<ApiResponse<AwardCategory[]>>("/api/v1/awards/categories");
    return response.data;
  },

  // Published prizes of every edition, with their year.
  getPalmares: async (): Promise<ApiResponse<PalmaresCategory[]>> => {
    const response = await apiClient.get<ApiResponse<PalmaresCategory[]>>("/api/v1/awards/palmares");
    return response.data;
  },

  nominate: async (categoryId: string, data: NominateRequest): Promise<ApiResponse<AwardCategory>> => {
    const response = await apiClient.post<ApiResponse<AwardCategory>>(
      `/api/v1/awards/categories/${categoryId}/nominations`,
      data,
    );
    return response.data;
  },

  removeNomination: async (categoryId: string, nomineeId: string): Promise<ApiResponse<AwardCategory>> => {
    const response = await apiClient.delete<ApiResponse<AwardCategory>>(
      `/api/v1/awards/categories/${categoryId}/nominations/${nomineeId}`,
    );
    return response.data;
  },

  vote: async (categoryId: string, data: VoteRequest): Promise<ApiResponse<AwardCategory>> => {
    const response = await apiClient.post<ApiResponse<AwardCategory>>(
      `/api/v1/awards/categories/${categoryId}/vote`,
      data,
    );
    return response.data;
  },

  getSettings: async (): Promise<ApiResponse<AwardSettings>> => {
    const response = await apiClient.get<ApiResponse<AwardSettings>>("/api/v1/awards/settings");
    return response.data;
  },
};
