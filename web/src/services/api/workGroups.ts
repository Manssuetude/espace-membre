// Work groups of a session (EM-071): drawn and reworked by the commission that holds
// manage_session_plan (Activités); the API checks the right on every call.
import apiClient from "./client";
import { ApiResponse } from "../../types/api";
import { WorkGroup, WorkGroupPlacement, WorkGroupsToManage } from "../../types/session";

const base = (sessionId: string) => `/api/v1/sessions/${sessionId}/groups`;

export const workGroupsApi = {
  getPermissions: async (sessionId: string): Promise<ApiResponse<{ canManageGroups: boolean }>> => {
    const response = await apiClient.get<ApiResponse<{ canManageGroups: boolean }>>(`${base(sessionId)}/permissions`);
    return response.data;
  },

  getToManage: async (sessionId: string): Promise<ApiResponse<WorkGroupsToManage>> => {
    const response = await apiClient.get<ApiResponse<WorkGroupsToManage>>(`${base(sessionId)}/manage`);
    return response.data;
  },

  draw: async (
    sessionId: string,
    data: { numberOfGroups: number; withLeaders: boolean },
  ): Promise<ApiResponse<WorkGroup[]>> => {
    const response = await apiClient.post<ApiResponse<WorkGroup[]>>(base(sessionId), data);
    return response.data;
  },

  place: async (sessionId: string, userId: string, data: WorkGroupPlacement): Promise<ApiResponse<WorkGroup[]>> => {
    const response = await apiClient.patch<ApiResponse<WorkGroup[]>>(`${base(sessionId)}/members/${userId}`, data);
    return response.data;
  },

  clear: async (sessionId: string): Promise<ApiResponse<null>> => {
    const response = await apiClient.delete<ApiResponse<null>>(base(sessionId));
    return response.data;
  },
};
