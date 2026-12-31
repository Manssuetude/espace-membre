import apiClient from "./client";
import { NotificationList } from "../../types/notification";

export const notificationsApi = {
  list: async (): Promise<NotificationList> => {
    const response = await apiClient.get<NotificationList>("/api/v1/notifications");
    return response.data;
  },

  markRead: async (id: string): Promise<void> => {
    await apiClient.post(`/api/v1/notifications/${id}/read`);
  },

  // Only the notifications created up to `until`: one arriving in the meantime stays unread
  markAllRead: async (until: string): Promise<{ updated: number }> => {
    const response = await apiClient.post<{ updated: number }>("/api/v1/notifications/read", { until });
    return response.data;
  },
};
