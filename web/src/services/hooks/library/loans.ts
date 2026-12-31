// Library hooks: Loans. Re-exported by useLibrary.ts (EM-087).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { libraryApi } from "../../api/library";
import { queryKeys } from "../../api/queryKeys";
import { CreateLibraryLoanRequest } from "../../../types/bibliotheque";

export const useCreateLibraryLoan = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ requestId, data }: { requestId: string; data: CreateLibraryLoanRequest }) =>
      libraryApi.createLoanFromRequest(requestId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyLoans });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      toast.success("Prêt créé");
    },
  });
};

export const useConfirmLibraryHandoverOwner = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (loanId: string) => libraryApi.confirmHandoverOwner(loanId),
    onSuccess: (_, loanId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyLoans });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryLoan(loanId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      toast.success("Remise confirmée côté propriétaire");
    },
  });
};

export const useConfirmLibraryHandoverBorrower = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (loanId: string) => libraryApi.confirmHandoverBorrower(loanId),
    onSuccess: (_, loanId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyLoans });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryLoan(loanId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      toast.success("Remise confirmée côté emprunteur");
    },
  });
};

export const useInitiateLibraryReturn = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (loanId: string) => libraryApi.initiateReturn(loanId),
    onSuccess: (_, loanId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyLoans });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryLoan(loanId) });
      toast.success("Retour initié");
    },
  });
};

export const useConfirmLibraryReturnOwner = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (loanId: string) => libraryApi.confirmReturnOwner(loanId),
    onSuccess: (_, loanId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyLoans });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryLoan(loanId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      toast.success("Retour confirmé");
    },
  });
};

export const useCancelLibraryLoan = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (loanId: string) => libraryApi.cancelLoan(loanId),
    onSuccess: (_, loanId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyLoans });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryLoan(loanId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      toast.success("Prêt annulé");
    },
  });
};

export const useMyLibraryLoans = (params?: {
  status?: "all" | "pending_handover" | "active" | "pending_return" | "completed" | "cancelled";
  page?: number;
  limit?: number;
}) => {
  return useQuery({
    queryKey: [...queryKeys.libraryMyLoans, params],
    queryFn: () => libraryApi.getMyLoans(params),
    select: (response) => response.data,
  });
};

export const useLibraryLoan = (loanId: string) => {
  return useQuery({
    queryKey: queryKeys.libraryLoan(loanId),
    queryFn: () => libraryApi.getLoan(loanId),
    select: (response) => response.data,
    enabled: !!loanId,
  });
};
