export interface DashboardStats {
  activeMembers: number;
  sessionsCompleted: number;
  newResources: number;
  participationRate: number;
}

export interface ThemeWindow {
  isOpen: boolean;
  closesAt?: string | null;
  daysUntilClose?: number | null;
}

export interface MemberDashboardData {
  stats: DashboardStats;
  upcomingSessions: Session[];
  activePolls: Poll[];
  // Latest published resources, with their session (EM-025).
  recentResources: (Resource & { sessionTitle?: string | null })[];
  themeWindow: ThemeWindow;
  awards?: AwardDashboardSummary | null;
  // Quick actions that depend on the member's rights (EM-025, EM-021).
  quickActions?: ResourcePublicationRights | null;
}

export interface AdminDashboardData {
  stats: {
    pendingThemes: number;
    pendingResources: number;
    recentFeedbacks: number;
    totalMembers: number;
  };
  pendingThemes: Array<{
    id: string;
    title: string;
    proposedBy: {
      id: string;
      name: string;
      avatar: string | null;
    };
    createdAt: string;
    daysAgo?: number;
  }>;
  activePolls: Poll[];
  pendingResources: Array<{
    id: string;
    title: string;
    type: string;
    submittedBy: {
      id: string;
      name: string;
    };
    createdAt: string;
    daysAgo?: number;
  }>;
  recentFeedbacks: Feedback[];
  upcomingSessions: Session[];
}

// Re-export types needed
import { Session } from "./session";
import { Poll } from "./sondage";
import { Resource, ResourcePublicationRights } from "./resource";
import { Feedback } from "./feedback";
import { AwardDashboardSummary } from "./award";
