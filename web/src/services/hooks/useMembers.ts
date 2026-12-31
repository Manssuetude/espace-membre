import { useQuery } from "@tanstack/react-query";
import { membersApi } from "../api/members";
import { queryKeys } from "../api/queryKeys";

export const useMembers = (params?: { search?: string; status?: string; page?: number; limit?: number }) => {
  return useQuery({
    queryKey: [...queryKeys.members, params],
    queryFn: () => membersApi.getMembers(params),
    select: (response) => response.data,
  });
};
