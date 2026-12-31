import apiClient from "./client";
import { ApiResponse } from "../../types/api";

// EM-017: what the QR of the room carries (/presence?f=<window>&c=<code>).
export interface ScanCheckRequest {
  windowId: string;
  code: string;
}

export interface ScanRequest {
  windowId?: string;
  code?: string;
  scanToken?: string;
}

export interface ScanResult {
  sessionId: string;
  sessionTitle: string;
  alreadyRecorded: boolean;
}

export const attendanceApi = {
  // Before the login: the code changes every 15 s, the token stands for it 10 minutes.
  checkScan: async (data: ScanCheckRequest): Promise<ApiResponse<{ scanToken: string }>> => {
    const response = await apiClient.post<ApiResponse<{ scanToken: string }>>("/api/v1/attendance/check", data);
    return response.data;
  },

  scan: async (data: ScanRequest): Promise<ApiResponse<ScanResult>> => {
    const response = await apiClient.post<ApiResponse<ScanResult>>("/api/v1/attendance/scan", data);
    return response.data;
  },
};
