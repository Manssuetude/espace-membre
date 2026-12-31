// Library hooks: Waiting list. Re-exported by useLibrary.ts (EM-087).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { libraryApi } from "../../api/library";
import { queryKeys } from "../../api/queryKeys";
import { normalizeCollection } from "./normalize";

export const useRequestLibraryBook = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (bookId: string) => libraryApi.requestBook(bookId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryNotifications });
      toast.success("Demande envoyée");
    },
  });
};

export const useLibraryBookRequests = (bookId: string, enabled = true) => {
  return useQuery({
    queryKey: queryKeys.libraryBookRequests(bookId),
    queryFn: () => libraryApi.getBookRequests(bookId),
    select: (response) => normalizeCollection(response.data),
    enabled: !!bookId && enabled,
  });
};

export const useAcceptLibraryRequest = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (requestId: string) => libraryApi.acceptRequest(requestId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBookRequestsRoot });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyLoans });
      toast.success("Offre acceptée");
    },
  });
};

export const useCancelLibraryRequest = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (requestId: string) => libraryApi.cancelRequest(requestId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBookRequestsRoot });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyLoans });
      toast.success("Demande annulée");
    },
  });
};

export const useExpireLibraryRequest = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (requestId: string) => libraryApi.expireRequest(requestId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBookRequestsRoot });
      toast.success("Demande expirée");
    },
  });
};
