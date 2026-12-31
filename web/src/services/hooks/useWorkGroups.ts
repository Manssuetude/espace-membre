import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { queryKeys } from "../api/queryKeys";
import { workGroupsApi } from "../api/workGroups";
import { WorkGroupPlacement } from "../../types/session";

// EM-071: true for a member of the commission that holds manage_session_plan.
export const useWorkGroupPermissions = (sessionId: string) =>
  useQuery({
    queryKey: queryKeys.workGroupPermissions(sessionId),
    queryFn: () => workGroupsApi.getPermissions(sessionId),
    select: (response) => response.data?.canManageGroups ?? false,
    enabled: !!sessionId,
  });

export const useWorkGroupsToManage = (sessionId: string, enabled: boolean) =>
  useQuery({
    queryKey: queryKeys.workGroupsToManage(sessionId),
    queryFn: () => workGroupsApi.getToManage(sessionId),
    select: (response) => response.data,
    enabled: !!sessionId && enabled,
  });

// The groups are shown from the session detail: refresh it and the screen of the commission.
const useRefresh = (sessionId: string) => {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ queryKey: queryKeys.session(sessionId) });
    queryClient.invalidateQueries({ queryKey: queryKeys.workGroupsToManage(sessionId) });
  };
};

export const useDrawWorkGroups = (sessionId: string) => {
  const refresh = useRefresh(sessionId);
  return useMutation({
    mutationFn: (data: { numberOfGroups: number; withLeaders: boolean }) => workGroupsApi.draw(sessionId, data),
    onSuccess: () => {
      refresh();
      toast.success("Groupes tirés");
    },
  });
};

export const usePlaceInWorkGroup = (sessionId: string) => {
  const refresh = useRefresh(sessionId);
  return useMutation({
    mutationFn: ({ userId, data }: { userId: string; data: WorkGroupPlacement }) =>
      workGroupsApi.place(sessionId, userId, data),
    onSuccess: refresh,
  });
};

export const useClearWorkGroups = (sessionId: string) => {
  const refresh = useRefresh(sessionId);
  return useMutation({
    mutationFn: () => workGroupsApi.clear(sessionId),
    onSuccess: () => {
      refresh();
      toast.success("Groupes supprimés");
    },
  });
};
