import apiClient from "./client";
import { ApiResponse, PaginatedUsersResponse } from "../../types/api";
import { DirectoryVisibility, User } from "../../types/auth";

export interface UserUpdateRequest {
  firstName?: string;
  lastName?: string;
  phone?: string;
  address?: string;
  postalCode?: string;
  city?: string;
  country?: string;
  avatar?: string;
  bio?: string;
}

export interface GetUsersParams {
  status?: "all" | "active" | "suspended";
  search?: string;
  page?: number;
  limit?: number;
}

export const usersApi = {
  // Get current user profile (full)
  // GET /api/v1/users/me
  getCurrentUserProfile: async (): Promise<ApiResponse<User>> => {
    const response = await apiClient.get<ApiResponse<User>>("/api/v1/users/me");
    return response.data;
  },

  // Update current user profile
  // PATCH /api/v1/users/me
  updateCurrentUserProfile: async (data: UserUpdateRequest): Promise<ApiResponse<User>> => {
    const response = await apiClient.patch<ApiResponse<User>>("/api/v1/users/me", data);
    return response.data;
  },

  // Choose what the directory shows of me (EM-014)
  // PATCH /api/v1/users/me/directory-visibility
  updateDirectoryVisibility: async (
    data: DirectoryVisibility,
  ): Promise<ApiResponse<{ directoryVisibility: DirectoryVisibility }>> => {
    const response = await apiClient.patch<ApiResponse<{ directoryVisibility: DirectoryVisibility }>>(
      "/api/v1/users/me/directory-visibility",
      data,
    );
    return response.data;
  },

  // Get all users (admin only)
  // GET /api/v1/users
  getUsers: async (params?: GetUsersParams): Promise<ApiResponse<PaginatedUsersResponse<User>>> => {
    const response = await apiClient.get<ApiResponse<PaginatedUsersResponse<User>>>("/api/v1/users", {
      params,
    });
    return response.data;
  },

  // Get user by ID (admin only)
  // Create user (admin only)
  // Update user (admin only)
};
