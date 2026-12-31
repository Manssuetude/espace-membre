// Wishlist of the member (kept for its future display). Part of libraryApi (EM-087).
import apiClient from "../client";
import { ApiResponse } from "../../../types/api";
import {
  LibraryMyWishlistResponse,
  LibraryWishlistItem,
  CreateLibraryWishlistItemRequest,
  UpdateLibraryWishlistItemRequest,
} from "../../../types/bibliotheque";
import { LIBRARY_BASE } from "./base";

export const libraryWishlistApi = {
  getMyWishlist: async (params?: {
    activeOnly?: boolean;
  }): Promise<ApiResponse<LibraryWishlistItem[] | LibraryMyWishlistResponse>> => {
    const response = await apiClient.get<ApiResponse<LibraryWishlistItem[] | LibraryMyWishlistResponse>>(
      `${LIBRARY_BASE}/wishlist/me`,
      { params },
    );
    return response.data;
  },

  createWishlistItem: async (data: CreateLibraryWishlistItemRequest): Promise<ApiResponse<LibraryWishlistItem>> => {
    const response = await apiClient.post<ApiResponse<LibraryWishlistItem>>(`${LIBRARY_BASE}/wishlist`, data);
    return response.data;
  },

  updateWishlistItem: async (
    itemId: string,
    data: UpdateLibraryWishlistItemRequest,
  ): Promise<ApiResponse<LibraryWishlistItem>> => {
    const response = await apiClient.patch<ApiResponse<LibraryWishlistItem>>(
      `${LIBRARY_BASE}/wishlist/${itemId}`,
      data,
    );
    return response.data;
  },

  deleteWishlistItem: async (itemId: string): Promise<ApiResponse<{ message: string }>> => {
    const response = await apiClient.delete<ApiResponse<{ message: string }>>(`${LIBRARY_BASE}/wishlist/${itemId}`);
    return response.data;
  },
};
