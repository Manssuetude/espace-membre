import apiClient from "./client";
import { ApiResponse, PaginatedResponse } from "../../types/api";
import { Session } from "../../types/session";

export const sessionsApi = {
  // Get all sessions
  getSessions: async (params?: {
    status?: string;
    theme?: string;
    search?: string;
    dateFrom?: string;
    dateTo?: string;
    page?: number;
    limit?: number;
  }): Promise<ApiResponse<PaginatedResponse<Session>>> => {
    const response = await apiClient.get<ApiResponse<PaginatedResponse<Session>>>("/api/v1/sessions", {
      params,
    });
    return response.data;
  },

  // Get session by ID
  getSession: async (id: string): Promise<ApiResponse<Session>> => {
    const response = await apiClient.get<ApiResponse<Session>>(`/api/v1/sessions/${id}`);
    return response.data;
  },

  // Register for session
  registerForSession: async (sessionId: string): Promise<ApiResponse<{ message: string }>> => {
    const response = await apiClient.post<ApiResponse<{ message: string }>>(`/api/v1/sessions/${sessionId}/register`);
    return response.data;
  },

  // Unregister from session
  unregisterFromSession: async (sessionId: string): Promise<ApiResponse<{ message: string }>> => {
    const response = await apiClient.delete<ApiResponse<{ message: string }>>(`/api/v1/sessions/${sessionId}/register`);
    return response.data;
  },

  // Rate session
  rateSession: async (
    sessionId: string,
    data: { rating: number; comment?: string },
  ): Promise<ApiResponse<{ message: string }>> => {
    const response = await apiClient.post<ApiResponse<{ message: string }>>(`/api/v1/sessions/${sessionId}/rate`, data);
    return response.data;
  },
};
