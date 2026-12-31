// EM-074: the member sees the answer of the Bureau to their invitation requests and the reason
// of a refusal, never who answered; nothing when they made no request.
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import MyInvitationRequests from "../MyInvitationRequests";
import { MyInvitationRequest } from "../../../types/invitation";

const hook = vi.hoisted(() => ({ data: [] as MyInvitationRequest[] }));
vi.mock("../../../services/hooks/useInvitations", () => ({
  useMyInvitationRequests: () => ({ data: hook.data }),
}));

const request = (fields: Partial<MyInvitationRequest>): MyInvitationRequest => ({
  id: "r-1",
  email: "toto@example.com",
  fullName: "Toto Exemple",
  sessionId: "s-1",
  sessionTitle: "Séance de janvier",
  status: "pending",
  reviewedAt: null,
  refusalReason: null,
  createdAt: "2026-12-30T10:00:00Z",
  ...fields,
});

describe("MyInvitationRequests", () => {
  it("shows nothing without a request", () => {
    hook.data = [];
    const { container } = render(<MyInvitationRequests />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows each answer and the reason of a refusal", () => {
    hook.data = [
      request({ id: "r-1" }),
      request({ id: "r-2", fullName: "Titi Exemple", status: "approved", reviewedAt: "2026-12-31T09:00:00Z" }),
      request({ id: "r-3", fullName: "Tata Exemple", status: "rejected", refusalReason: "Séance complète" }),
    ];
    render(<MyInvitationRequests />);
    expect(screen.getByText("Mes demandes d'invitation")).toBeInTheDocument();
    expect(screen.getByText("En attente")).toBeInTheDocument();
    expect(screen.getByText("Acceptée")).toBeInTheDocument();
    expect(screen.getByText("Refusée")).toBeInTheDocument();
    expect(screen.getByText(/Séance complète/)).toBeInTheDocument();
    expect(screen.getAllByText(/Raison du refus/)).toHaveLength(1);
  });
});
