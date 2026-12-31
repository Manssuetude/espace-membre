import { useMutation, useQueryClient } from "@tanstack/react-query";
import { attendanceApi, ScanCheckRequest, ScanRequest } from "../api/attendance";
import { queryKeys } from "../api/queryKeys";

// EM-017: scan of the attendance QR. Errors are shown by the page (410: QR no longer valid,
// 403: not registered, with the message set in the Espace Bureau).
export const useCheckScan = () =>
  useMutation({
    mutationFn: (data: ScanCheckRequest) => attendanceApi.checkScan(data),
  });

export const useScanAttendance = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ScanRequest) => attendanceApi.scan(data),
    onSuccess: (response) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.session(response.data.sessionId) });
    },
  });
};
