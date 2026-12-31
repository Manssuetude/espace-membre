import { Feedback } from "./feedback";

export interface PollHistoryItem {
  pollId: string;
  pollTitle: string;
  pollQuestion: string;
  votedAt: string;
  allChoices: Array<{
    optionId: string;
    optionLabel: string;
  }>;
  userChoices: Array<{
    optionId: string;
    optionLabel: string;
  }>;
}

export interface SessionAttendanceHistoryItem {
  sessionId: string;
  sessionTitle: string;
  sessionDate: string;
  startTime: string;
  endTime: string;
  status: "upcoming" | "ongoing" | "completed" | "cancelled";
  registeredAt: string;
  attended: boolean;
  rating: number | null;
  comment: string | null;
}

export interface Member {
  id: string;
  email: string;
  firstName: string;
  lastName: string;
  name: string;
  role: "member" | "admin" | "super admin" | "guest";
  avatar?: string;
  phone?: string;
  studentNumber?: string;
  university?: string;
  address?: string;
  city?: string;
  postalCode?: string;
  country?: string;
  bio?: string;
  // Shown in the directory only if the member made them visible (EM-014), else null.
  personalEmail?: string | null;
  jobTitle?: string | null;
  status: "active" | "inactive" | "suspended";
  memberSince: string;
  sessionsCount?: number;
  feedbacksCount?: number;
  themesCount?: number;
  createdAt?: string;
  updatedAt?: string;
  lastLogin?: string | null;
  pollHistory?: PollHistoryItem[];
  feedbacksHistory?: Feedback[];
  sessionAttendanceHistory?: SessionAttendanceHistoryItem[];
}

export interface MemberStats {
  totalMembers: number;
  activeMembers: number;
  administrators: number;
  inactive: number;
  guests: number;
}

export interface MembersResponse {
  data: Member[];
  total: number;
  page: number;
  limit: number;
  totalPages: number;
  stats: MemberStats;
}
