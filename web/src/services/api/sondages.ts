import apiClient from "./client";
import { ApiResponse, PaginatedResponse } from "../../types/api";
import { Poll, VoteRequest } from "../../types/sondage";

export const sondagesApi = {
  // Get all polls
  getSondages: async (params?: {
    status?: string;
    page?: number;
    limit?: number;
  }): Promise<ApiResponse<PaginatedResponse<Poll>>> => {
    const response = await apiClient.get<ApiResponse<PaginatedResponse<Poll>>>("/api/v1/polls", {
      params: {
        status: params?.status || "all",
        page: params?.page || 1,
        limit: params?.limit || 10,
      },
    });
    return response.data;
  },

  // Vote on poll
  vote: async (
    pollId: string,
    data: VoteRequest,
  ): Promise<ApiResponse<{ message: string; pollId: string; optionId: string }>> => {
    const response = await apiClient.post<ApiResponse<{ message: string; pollId: string; optionId: string }>>(
      `/api/v1/polls/${pollId}/vote`,
      data,
    );
    return response.data;
  },
};
