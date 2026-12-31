// Waiting list: requests on a book. Part of libraryApi (EM-087).
import apiClient from "../client";
import { ApiResponse } from "../../../types/api";
import { LibraryBookRequest } from "../../../types/bibliotheque";
import { LIBRARY_BASE } from "./base";

export const libraryQueueApi = {
  requestBook: async (bookId: string): Promise<ApiResponse<LibraryBookRequest>> => {
    const response = await apiClient.post<ApiResponse<LibraryBookRequest>>(`${LIBRARY_BASE}/books/${bookId}/request`);
    return response.data;
  },

  getBookRequests: async (bookId: string): Promise<ApiResponse<LibraryBookRequest[]>> => {
    const response = await apiClient.get<ApiResponse<LibraryBookRequest[]>>(`${LIBRARY_BASE}/books/${bookId}/requests`);
    return response.data;
  },

  acceptRequest: async (requestId: string): Promise<ApiResponse<LibraryBookRequest>> => {
    const response = await apiClient.post<ApiResponse<LibraryBookRequest>>(
      `${LIBRARY_BASE}/requests/${requestId}/accept`,
    );
    return response.data;
  },

  cancelRequest: async (requestId: string): Promise<ApiResponse<LibraryBookRequest>> => {
    const response = await apiClient.post<ApiResponse<LibraryBookRequest>>(
      `${LIBRARY_BASE}/requests/${requestId}/cancel`,
    );
    return response.data;
  },

  expireRequest: async (requestId: string): Promise<ApiResponse<LibraryBookRequest>> => {
    const response = await apiClient.post<ApiResponse<LibraryBookRequest>>(
      `${LIBRARY_BASE}/requests/${requestId}/expire`,
    );
    return response.data;
  },
};
