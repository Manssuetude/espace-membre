// Loans: creation, handover, return, cancellation. Part of libraryApi (EM-087).
import apiClient from "../client";
import { ApiResponse } from "../../../types/api";
import { LibraryLoan, LibraryLoanListResponse, CreateLibraryLoanRequest } from "../../../types/bibliotheque";
import { LIBRARY_BASE } from "./base";

export const libraryLoansApi = {
  createLoanFromRequest: async (
    requestId: string,
    data: CreateLibraryLoanRequest,
  ): Promise<ApiResponse<LibraryLoan>> => {
    const response = await apiClient.post<ApiResponse<LibraryLoan>>(
      `${LIBRARY_BASE}/requests/${requestId}/create-loan`,
      data,
    );
    return response.data;
  },

  confirmHandoverOwner: async (loanId: string): Promise<ApiResponse<LibraryLoan>> => {
    const response = await apiClient.post<ApiResponse<LibraryLoan>>(
      `${LIBRARY_BASE}/loans/${loanId}/confirm-handover/owner`,
    );
    return response.data;
  },

  confirmHandoverBorrower: async (loanId: string): Promise<ApiResponse<LibraryLoan>> => {
    const response = await apiClient.post<ApiResponse<LibraryLoan>>(
      `${LIBRARY_BASE}/loans/${loanId}/confirm-handover/borrower`,
    );
    return response.data;
  },

  initiateReturn: async (loanId: string): Promise<ApiResponse<LibraryLoan>> => {
    const response = await apiClient.post<ApiResponse<LibraryLoan>>(`${LIBRARY_BASE}/loans/${loanId}/initiate-return`);
    return response.data;
  },

  confirmReturnOwner: async (loanId: string): Promise<ApiResponse<LibraryLoan>> => {
    const response = await apiClient.post<ApiResponse<LibraryLoan>>(
      `${LIBRARY_BASE}/loans/${loanId}/confirm-return/owner`,
    );
    return response.data;
  },

  cancelLoan: async (loanId: string): Promise<ApiResponse<LibraryLoan>> => {
    const response = await apiClient.post<ApiResponse<LibraryLoan>>(`${LIBRARY_BASE}/loans/${loanId}/cancel`);
    return response.data;
  },

  getMyLoans: async (params?: {
    status?: "all" | "pending_handover" | "active" | "pending_return" | "completed" | "cancelled";
    page?: number;
    limit?: number;
  }): Promise<ApiResponse<LibraryLoanListResponse>> => {
    const response = await apiClient.get<ApiResponse<LibraryLoanListResponse>>(`${LIBRARY_BASE}/loans/me`, {
      params,
    });
    return response.data;
  },

  getLoan: async (loanId: string): Promise<ApiResponse<LibraryLoan>> => {
    const response = await apiClient.get<ApiResponse<LibraryLoan>>(`${LIBRARY_BASE}/loans/id/${loanId}`);
    return response.data;
  },
};
