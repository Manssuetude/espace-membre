import apiClient from "./client";
import { ApiResponse, PaginatedResponse } from "../../types/api";
import { Theme, CreateThemeRequest, ThemeWindowStatus } from "../../types/theme";

// Côté membre seulement : les fenêtres, les décisions et les votes de thèmes sont dans l'Espace Bureau (EM-026).
export const themesApi = {
  getWindowStatus: async (): Promise<ApiResponse<ThemeWindowStatus>> => {
    const response = await apiClient.get<ApiResponse<ThemeWindowStatus>>("/api/v1/themes/window/status");
    return response.data;
  },

  getThemes: async (params?: {
    status?: string;
    page?: number;
    limit?: number;
  }): Promise<ApiResponse<PaginatedResponse<Theme>>> => {
    const response = await apiClient.get<ApiResponse<PaginatedResponse<Theme>>>("/api/v1/themes", {
      params,
    });
    return response.data;
  },

  createTheme: async (data: CreateThemeRequest): Promise<ApiResponse<Theme>> => {
    const response = await apiClient.post<ApiResponse<Theme>>("/api/v1/themes", data);
    return response.data;
  },
};
