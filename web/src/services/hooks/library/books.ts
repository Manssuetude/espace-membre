// Library hooks: Books. Re-exported by useLibrary.ts (EM-087).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { libraryApi } from "../../api/library";
import { queryKeys } from "../../api/queryKeys";
import {
  CreateLibraryBookRequest,
  UpdateLibraryBookRequest,
  UpdateLibraryBookAvailabilityRequest,
  LibraryBookCategory,
} from "../../../types/bibliotheque";
import { normalizePaginated } from "./normalize";

export const useLibraryBooks = (params?: {
  search?: string;
  category?: LibraryBookCategory;
  status?: "all" | "available" | "loaned" | "paused";
  ownerId?: string;
  availableOnly?: boolean;
  page?: number;
  limit?: number;
}) => {
  return useQuery({
    queryKey: [...queryKeys.libraryBooks, params],
    queryFn: () => libraryApi.getBooks(params),
    select: (response) => response.data,
  });
};

export const useLibraryBook = (bookId: string) => {
  return useQuery({
    queryKey: queryKeys.libraryBook(bookId),
    queryFn: () => libraryApi.getBook(bookId),
    select: (response) => response.data,
    enabled: !!bookId,
  });
};

export const useMyLibraryBooks = (params?: {
  search?: string;
  category?: LibraryBookCategory;
  status?: "all" | "available" | "loaned" | "paused";
  page?: number;
  limit?: number;
}) => {
  return useQuery({
    queryKey: [...queryKeys.libraryMyBooks, params],
    queryFn: () => libraryApi.getMyBooks(params),
    select: (response) => normalizePaginated(response.data),
  });
};

export const useCreateLibraryBook = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CreateLibraryBookRequest) => libraryApi.createBook(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyBooks });
      toast.success("Livre ajouté avec succès");
    },
  });
};

export const useUpdateLibraryBook = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ bookId, data }: { bookId: string; data: UpdateLibraryBookRequest }) =>
      libraryApi.updateBook(bookId, data),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyBooks });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBook(variables.bookId) });
      toast.success("Livre mis à jour");
    },
  });
};

export const useUpdateLibraryBookAvailability = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ bookId, data }: { bookId: string; data: UpdateLibraryBookAvailabilityRequest }) =>
      libraryApi.updateBookAvailability(bookId, data),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyBooks });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBook(variables.bookId) });
      toast.success("Disponibilité mise à jour");
    },
  });
};

export const useDeleteLibraryBook = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (bookId: string) => libraryApi.deleteBook(bookId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryBooks });
      queryClient.invalidateQueries({ queryKey: queryKeys.libraryMyBooks });
      toast.success("Livre supprimé");
    },
  });
};
