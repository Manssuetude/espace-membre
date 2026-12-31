// EM-089: reference render of the commissions page, frozen before the split of its modals.
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import Commissions from "../Commissions";

const leader = { id: "u-2", firstName: "Toto", lastName: "Exemple", avatarUrl: null };
const commissions = [
  {
    id: "c-1",
    name: "Commission Lecture",
    description: "Lire ensemble",
    status: "active",
    memberCount: 4,
    maxMembers: 10,
    createdAt: "2026-01-10T10:00:00Z",
    leaders: [leader],
  },
  {
    id: "c-2",
    name: "Commission Cinéma",
    description: null,
    status: "active",
    memberCount: 2,
    maxMembers: null,
    createdAt: "2026-02-01T10:00:00Z",
    leaders: [],
  },
  {
    id: "c-3",
    name: "Commission Pleine",
    description: "Complète",
    status: "active",
    memberCount: 5,
    maxMembers: 5,
    createdAt: "2026-03-01T10:00:00Z",
    leaders: [leader, { ...leader, id: "u-3", firstName: "Titi" }],
  },
  {
    id: "c-4",
    name: "Commission Ouverte",
    description: "Ouverte à tous",
    status: "active",
    memberCount: 1,
    maxMembers: 8,
    createdAt: "2026-03-05T10:00:00Z",
    leaders: [leader],
  },
];
const mine = [
  {
    id: "c-1",
    name: "Commission Lecture",
    description: "Lire ensemble",
    isLeader: false,
    joinedAt: "2026-04-01T10:00:00Z",
    memberCount: 4,
  },
];
const applications = [
  {
    id: "a-1",
    commission_id: "c-2",
    commission_name: "Commission Cinéma",
    reason: "J'aime le cinéma depuis toujours",
    status: "pending",
    created_at: "2026-05-01T10:00:00Z",
  },
];

vi.mock("../../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-1", role: "member" } }) }));
vi.mock("../../../services/hooks/useCommissions", () => {
  const mutation = () => ({ mutate: vi.fn(), isPending: false });
  return {
    useCommissions: () => ({
      data: { data: commissions, total: 4, page: 1, limit: 10, totalPages: 1 },
      isLoading: false,
    }),
    useMyCommissions: () => ({ data: mine, isLoading: false }),
    useMyApplications: () => ({ data: applications, isLoading: false }),
    useApplyToCommission: mutation,
    useWithdrawApplication: mutation,
  };
});

const html = () =>
  render(
    <MemoryRouter>
      <Commissions />
    </MemoryRouter>,
  ).container;

describe("Commissions reference render (EM-089)", () => {
  it("page", () => expect(html().innerHTML).toMatchSnapshot());
  it("apply modal with a reason", () => {
    const container = html();
    fireEvent.click(screen.getAllByRole("button", { name: /Candidater/ })[0]);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Je veux participer" } });
    expect(container.innerHTML).toMatchSnapshot();
  });
  it("withdraw modal", () => {
    const container = html();
    fireEvent.click(screen.getByRole("button", { name: /^Retirer$/ }));
    expect(container.innerHTML).toMatchSnapshot();
  });
});
