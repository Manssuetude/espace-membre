export interface ValidateInviteResponse {
  valid: boolean;
  email: string | null;
  sessionId: string | null;
  sessionTitle: string | null;
  expiresAt: string | null;
  message: string | null;
}

export type InvitationRequestStatus = "pending" | "approved" | "rejected";

export interface InvitationRequest {
  id: string;
  email: string;
  fullName: string;
  reason: string;
  sessionId: string;
  sessionTitle: string | null;
  requestedBy: string;
  requestedByName: string | null;
  status: InvitationRequestStatus;
  reviewedAt: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface CreateInvitationRequestRequest {
  email: string;
  fullName: string;
  reason: string;
  sessionId: string;
}

// A request of the connected member (EM-074): the answer of the Bureau and the reason of a
// refusal, never who answered.
export interface MyInvitationRequest {
  id: string;
  email: string;
  fullName: string;
  sessionId: string;
  sessionTitle: string | null;
  status: InvitationRequestStatus;
  reviewedAt: string | null;
  refusalReason: string | null;
  createdAt: string;
}
