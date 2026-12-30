import apiClient from "./client";
import {
  CommissionDetail,
  CommissionListResponse,
  CommissionApplicationListResponse,
  CommissionApplication,
  MyCommission,
  MyCommissionApplication,
  ApplyToCommissionRequest,
  RejectApplicationRequest,
} from "../../types/commission";

export const commissionsApi = {
  // List all commissions
  getCommissions: async (params?: { status?: "active" | "archived"; page?: number; limit?: number }) => {
    const response = await apiClient.get<{ success: boolean; data: CommissionListResponse }>("/api/v1/commissions", {
      params,
    });
    return response.data;
  },

  // Get commission details
  getCommission: async (id: string) => {
    const response = await apiClient.get<{ success: boolean; data: CommissionDetail }>(`/api/v1/commissions/${id}`);
    return response.data;
  },

  // List applications for a commission (super admin or leader)
  getApplications: async (
    id: string,
    params?: {
      status?: "pending" | "approved" | "rejected";
      page?: number;
      limit?: number;
    },
  ) => {
    const response = await apiClient.get<{ success: boolean; data: CommissionApplicationListResponse }>(
      `/api/v1/commissions/${id}/applications`,
      {
        params,
      },
    );
    return response.data;
  },

  // Approve application (super admin or leader)
  approveApplication: async (commissionId: string, applicationId: string) => {
    const response = await apiClient.post<{ success: boolean; message: string; data: CommissionApplication }>(
      `/api/v1/commissions/${commissionId}/applications/${applicationId}/approve`,
    );
    return response.data;
  },

  // Reject application (super admin or leader)
  rejectApplication: async (commissionId: string, applicationId: string, data?: RejectApplicationRequest) => {
    const response = await apiClient.post<{ success: boolean; message: string; data: CommissionApplication }>(
      `/api/v1/commissions/${commissionId}/applications/${applicationId}/reject`,
      data || {},
    );
    return response.data;
  },

  // Apply to commission
  applyToCommission: async (id: string, data: ApplyToCommissionRequest) => {
    const response = await apiClient.post<{ success: boolean; message: string; data: CommissionApplication }>(
      `/api/v1/commissions/${id}/apply`,
      data,
    );
    return response.data;
  },

  // Withdraw application
  withdrawApplication: async (id: string) => {
    const response = await apiClient.delete<{ success: boolean; message: string }>(`/api/v1/commissions/${id}/apply`);
    return response.data;
  },

  // Get my commissions (memberships)
  getMyCommissions: async () => {
    const response = await apiClient.get<{ success: boolean; data: MyCommission[] }>("/api/v1/commissions/me");
    return response.data;
  },

  // Get my applications
  getMyApplications: async () => {
    const response = await apiClient.get<{ success: boolean; data: MyCommissionApplication[] }>(
      "/api/v1/commissions/me/applications",
    );
    return response.data;
  },
};
