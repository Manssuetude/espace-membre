import { useQuery, useMutation, useQueryClient, UseQueryOptions } from "@tanstack/react-query";
import { resourcesApi } from "../api/resources";
import { queryKeys } from "../api/queryKeys";
import { CreateResourceRequest, ResourceKind, UpdateResourceRequest } from "../../types/resource";
import { toast } from "sonner";
import { ApiResponse, PaginatedResponse } from "../../types/api";
import { Resource } from "../../types/resource";
import { Session } from "../../types/session";

export type ResourceSessionHistoryEntry = {
  session: Session;
  resources: Resource[];
};

export const useResources = (
  params?: {
    sessionId?: string;
    type?: string;
    category?: string;
    search?: string;
    status?: string;
    page?: number;
    limit?: number;
  },
  options?: Partial<
    Omit<
      UseQueryOptions<ApiResponse<PaginatedResponse<Resource>>, Error, PaginatedResponse<Resource>>,
      "queryKey" | "queryFn" | "select"
    >
  >,
) => {
  return useQuery({
    queryKey: [...queryKeys.resources, params],
    queryFn: () => resourcesApi.getResources(params),
    select: (response) => response.data,
    ...options,
  });
};

export const useResourceSessionsHistory = (
  params?: {
    theme?: string;
    page?: number;
    limit?: number;
  },
  options?: Partial<
    Omit<
      UseQueryOptions<
        ApiResponse<PaginatedResponse<ResourceSessionHistoryEntry>>,
        Error,
        PaginatedResponse<ResourceSessionHistoryEntry>
      >,
      "queryKey" | "queryFn" | "select"
    >
  >,
) => {
  return useQuery({
    queryKey: [...queryKeys.resourceSessionsHistory, params],
    queryFn: () => resourcesApi.getResourceSessionsHistory(params),
    select: (response) => response.data,
    ...options,
  });
};

export const useUpdateResource = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: UpdateResourceRequest }) => resourcesApi.updateResource(id, data),
    onSuccess: (response, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.resources });
      queryClient.invalidateQueries({ queryKey: queryKeys.resource(variables.id) });
      toast.success(response.message || "Ressource mise à jour avec succès");
    },
    onError: () => {
      // Error toast is handled by API client interceptor
    },
  });
};

export const useDeleteResource = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => resourcesApi.deleteResource(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.resources });
      toast.success("Ressource supprimée avec succès");
    },
    onError: () => {
      // Error toast is handled by API client interceptor
    },
  });
};

// What the member may publish (EM-021): the publish button only shows when allowed.
export const useResourcePublicationRights = () => {
  return useQuery({
    queryKey: queryKeys.resourcePublicationRights,
    queryFn: () => resourcesApi.getPublicationRights(),
    select: (response) => response.data,
  });
};

// Themes of the sessions that have resources, to browse by theme (EM-021).
export const useResourceThemes = () => {
  return useQuery({
    queryKey: queryKeys.resourceThemes,
    queryFn: () => resourcesApi.getResourceThemes(),
    select: (response) => response.data,
  });
};

// Publication by a commission that holds the capability (EM-021): visible at once.
export const usePublishResource = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CreateResourceRequest & { file?: File; kind?: ResourceKind }) =>
      resourcesApi.createResource(data),
    onSuccess: (response) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.resources });
      toast.success(response.message || "Ressource publiée");
    },
  });
};
