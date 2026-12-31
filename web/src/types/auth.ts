export interface User {
  id: string;
  email: string;
  name?: string; // Computed from firstName + lastName
  firstName: string;
  lastName: string;
  role: "member" | "admin" | "super_admin" | "guest";
  avatar?: string | null;
  phone?: string | null;
  address?: string | null;
  postalCode?: string | null;
  city?: string | null;
  country?: string | null;
  bio?: string | null;
  status?: "active" | "suspended";
  memberSince?: string | null;
  createdAt?: string | null;
  updatedAt?: string | null;
  lastLogin?: string | null;
  // Only in the member's own profile (/users/me): what the directory shows of them (EM-014).
  directoryVisibility?: DirectoryVisibility | null;
}

export type DirectoryVisibilityKey =
  "phone" | "personal_email" | "city" | "birth_date" | "job_title" | "links" | "cv_url";

export type DirectoryVisibility = Partial<Record<DirectoryVisibilityKey, boolean>>;

export interface LoginRequest {
  email: string;
}

export interface VerifyOTPRequest {
  email: string;
  otp: string;
}

export interface AuthResponse {
  user: User;
  token: string;
  refreshToken?: string;
}

export interface SendOTPResponse {
  message: string;
  expiresIn: number;
}
