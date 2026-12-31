// Common API response types
export interface ApiResponse<T> {
  data: T;
  message?: string;
  success: boolean;
}

export interface PaginatedResponse<T> {
  data: T[];
  total: number;
  page: number;
  limit: number;
  totalPages: number;
}

export interface UserListStats {
  totalMembers?: number;
  activeMembers?: number;
  administrators?: number;
  inactive?: number;
  guests?: number;
}

export interface PaginatedUsersResponse<T> extends PaginatedResponse<T> {
  stats: UserListStats;
}

// Auth types
export interface LoginRequest {
  email: string;
}

export interface VerifyOTPRequest {
  email: string;
  otp: string;
}

export interface SendOTPResponse {
  message: string;
  expiresIn: number;
}

// EM-023: the session a guest whose access ended may still give their opinion on.
export interface GuestRatingSession {
  id: string;
  title: string;
}

export interface AuthResponse {
  accessToken: string;
  refreshToken: string | null;
  user: import("./auth").User;
  // Set only for such a guest: their token opens the rating route and nothing else.
  guestRatingSession?: GuestRatingSession | null;
}
