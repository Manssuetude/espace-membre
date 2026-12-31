import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { themesApi } from "../api/themes";
import { queryKeys } from "../api/queryKeys";
import { CreateThemeRequest } from "../../types/theme";
import { toast } from "sonner";

export const useThemeWindowStatus = () => {
  return useQuery({
    queryKey: queryKeys.themeWindowStatus,
    queryFn: () => themesApi.getWindowStatus(),
    select: (response) => response.data,
    refetchInterval: 60000, // Refetch every minute to keep status updated
  });
};

export const useThemes = (params?: { status?: string; page?: number; limit?: number }) => {
  return useQuery({
    queryKey: [...queryKeys.themes, params],
    queryFn: () => themesApi.getThemes(params),
    select: (response) => response.data,
  });
};

export const useCreateTheme = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CreateThemeRequest) => themesApi.createTheme(data),
    onSuccess: (response) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.themes });
      queryClient.invalidateQueries({ queryKey: queryKeys.themeWindowStatus }); // Refresh userProposals
      toast.success(response.message || "Thème proposé avec succès");
    },
    onError: () => {
      // Error toast is handled by API client interceptor
    },
  });
};
