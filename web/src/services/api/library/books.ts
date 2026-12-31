// Books: list, detail, proposal, update, availability, deletion. Part of libraryApi (EM-087).
import apiClient from "../client";
import { ApiResponse } from "../../../types/api";
import {
  LibraryBook,
  LibraryBookListResponse,
  CreateLibraryBookRequest,
  UpdateLibraryBookRequest,
  UpdateLibraryBookAvailabilityRequest,
  LibraryBookCategory,
} from "../../../types/bibliotheque";
import { LIBRARY_BASE } from "./base";

const appendIfDefined = (formData: FormData, key: string, value: string | number | undefined | null) => {
  if (value !== undefined && value !== null && value !== "") {
    formData.append(key, String(value));
  }
};

const toBookFormData = (data: CreateLibraryBookRequest | UpdateLibraryBookRequest) => {
  const formData = new FormData();

  appendIfDefined(formData, "title", data.title);
  appendIfDefined(formData, "author", data.author);
  appendIfDefined(formData, "description", data.description);
  appendIfDefined(formData, "comment", data.comment);
  appendIfDefined(formData, "category", data.category);
  appendIfDefined(formData, "pageCount", data.pageCount);
  appendIfDefined(formData, "language", data.language);
  appendIfDefined(formData, "condition", data.condition);
  appendIfDefined(formData, "availabilityMode", data.availabilityMode);
  appendIfDefined(formData, "availableFrom", data.availableFrom);
  appendIfDefined(formData, "defaultLoanDays", data.defaultLoanDays);

  if (data.image) {
    formData.append("image", data.image);
  }

  return formData;
};

export const libraryBooksApi = {
  getBooks: async (params?: {
    search?: string;
    category?: LibraryBookCategory;
    status?: "all" | "available" | "loaned" | "paused";
    ownerId?: string;
    availableOnly?: boolean;
    page?: number;
    limit?: number;
  }): Promise<ApiResponse<LibraryBookListResponse>> => {
    const response = await apiClient.get<ApiResponse<LibraryBookListResponse>>(`${LIBRARY_BASE}/books`, {
      params,
    });
    return response.data;
  },

  getBook: async (bookId: string): Promise<ApiResponse<LibraryBook>> => {
    const response = await apiClient.get<ApiResponse<LibraryBook>>(`${LIBRARY_BASE}/books/${bookId}`);
    return response.data;
  },

  getMyBooks: async (params?: {
    search?: string;
    category?: LibraryBookCategory;
    status?: "all" | "available" | "loaned" | "paused";
    page?: number;
    limit?: number;
  }): Promise<ApiResponse<LibraryBookListResponse | LibraryBook[]>> => {
    const response = await apiClient.get<ApiResponse<LibraryBookListResponse | LibraryBook[]>>(
      `${LIBRARY_BASE}/books/mine`,
      { params },
    );
    return response.data;
  },

  createBook: async (data: CreateLibraryBookRequest): Promise<ApiResponse<LibraryBook>> => {
    const formData = toBookFormData(data);
    const response = await apiClient.post<ApiResponse<LibraryBook>>(`${LIBRARY_BASE}/books`, formData, {
      headers: { "Content-Type": undefined },
    });
    return response.data;
  },

  updateBook: async (bookId: string, data: UpdateLibraryBookRequest): Promise<ApiResponse<LibraryBook>> => {
    const formData = toBookFormData(data);
    const response = await apiClient.patch<ApiResponse<LibraryBook>>(`${LIBRARY_BASE}/books/${bookId}`, formData, {
      headers: { "Content-Type": undefined },
    });
    return response.data;
  },

  updateBookAvailability: async (
    bookId: string,
    data: UpdateLibraryBookAvailabilityRequest,
  ): Promise<ApiResponse<LibraryBook>> => {
    const response = await apiClient.patch<ApiResponse<LibraryBook>>(
      `${LIBRARY_BASE}/books/${bookId}/availability`,
      data,
    );
    return response.data;
  },

  deleteBook: async (bookId: string): Promise<ApiResponse<{ message: string }>> => {
    const response = await apiClient.delete<ApiResponse<{ message: string }>>(`${LIBRARY_BASE}/books/${bookId}`);
    return response.data;
  },
};
