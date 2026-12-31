import { Resource } from "./resource";
import { Poll } from "./sondage";
import { Location } from "./location";

export interface Attendant {
  id: string;
  firstName: string;
  lastName: string;
  name: string;
  avatar: string | null;
  attended: boolean;
}

// Opinions are anonymous (EM-020): the API sends rating and comment only. The other
// fields are no longer sent; they stay optional for the v1 admin screen until EM-026.
export interface SessionRating {
  rating: number;
  comment: string | null;
  userId?: string;
  userName?: string;
  attended?: boolean;
  ratedAt?: string;
}

export interface UserRating {
  rating: number;
  comment: string | null;
  attended: boolean;
}

export interface Session {
  id: string;
  title: string;
  description: string | null;
  theme: string | null;
  type: "workshop" | "conference" | "group" | "individual";
  date: string | null;
  startTime: string | null;
  endTime: string | null;
  duration: string | null;
  locationId: string | null;
  location: Location | null;
  isOnline: boolean;
  maxParticipants: number;
  registered: number;
  isRegistered?: boolean;
  // EM-016: seats left, registrations open until the start, message set in the EB when full.
  placesRemaining?: number;
  registrationOpen?: boolean;
  isFull?: boolean;
  fullMessage?: string | null;
  // Computed by the API at read time, in Paris time (EM-016).
  status: "upcoming" | "ongoing" | "completed" | "cancelled";
  // Reason of a cancellation, when the Espace Bureau gives one.
  cancellationReason?: string | null;
  objectives: string[];
  attendanceRate: number | null;
  averageGrade: number | null;
  attended?: boolean;
  attendants?: Attendant[];
  workGroups?: WorkGroup[];
  resources?: Resource[];
  polls?: Poll[];
  ratings?: SessionRating[];
  totalRatings?: number;
  userRating?: UserRating | null;
  // EM-020: the opinion can be given until one week after the end of the session.
  ratingOpen?: boolean | null;
  ratingDeadline?: string | null;
  ratingReminderSent?: boolean;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface WorkGroup {
  id: string;
  name: string;
  letter: string;
  color: "primary" | "accent" | "secondary" | "success";
  members: GroupMember[];
  sessionId: string;
}

export interface GroupMember {
  id: string;
  name: string;
  avatar?: string;
  isLeader?: boolean;
}

export interface CreateSessionRequest {
  title: string;
  description?: string;
  theme?: string;
  type: "workshop" | "conference" | "group" | "individual";
  date?: string;
  startTime?: string;
  endTime?: string;
  locationId?: string;
  isOnline: boolean;
  maxParticipants: number;
  objectives?: string[];
}

export interface UpdateSessionRequest extends Partial<CreateSessionRequest> {
  status?: Session["status"];
}

export interface CreateGroupRequest {
  numberOfGroups: number;
  isRandom?: boolean;
  assignments?: { [memberId: string]: number };
}

export interface SessionRegistrationRequest {
  sessionId: string;
}
