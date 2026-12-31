// Alerts and due reminders (kept for their future display). Part of libraryApi (EM-087).
import apiClient from "../client";
import { ApiResponse } from "../../../types/api";
import { LibraryNotification, LibraryNotificationListResponse } from "../../../types/bibliotheque";
import { LIBRARY_BASE } from "./base";

export const libraryAlertsApi = {
  getNotifications: async (params?: {
    unreadOnly?: boolean;
    page?: number;
    limit?: number;
  }): Promise<ApiResponse<LibraryNotificationListResponse | LibraryNotification[]>> => {
    const response = await apiClient.get<ApiResponse<LibraryNotificationListResponse | LibraryNotification[]>>(
      `${LIBRARY_BASE}/notifications`,
      { params },
    );
    return response.data;
  },

  markNotificationRead: async (notificationId: string): Promise<ApiResponse<LibraryNotification>> => {
    const response = await apiClient.post<ApiResponse<LibraryNotification>>(
      `${LIBRARY_BASE}/notifications/${notificationId}/read`,
    );
    return response.data;
  },

  triggerDueReminders: async (daysBefore = 3): Promise<ApiResponse<{ message: string }>> => {
    const response = await apiClient.post<ApiResponse<{ message: string }>>(
      `${LIBRARY_BASE}/loans/reminders/due`,
      undefined,
      { params: { daysBefore } },
    );
    return response.data;
  },
};
