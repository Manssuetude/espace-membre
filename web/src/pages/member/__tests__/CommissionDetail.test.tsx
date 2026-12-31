// EM-089: reference render of a commission page, frozen before the split of its modals.
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import CommissionDetail from "../CommissionDetail";

const leader = { id: "u-2", firstName: "Toto", lastName: "Exemple", avatarUrl: null };
const base = {
  id: "c-1",
  name: "Commission Lecture",
  description: "Lire ensemble",
  status: "active",
  memberCount: 2,
  maxMembers: 10,
  createdAt: "2026-01-10T10:00:00Z",
  updatedAt: "2026-02-10T10:00:00Z",
  leaders: [leader],
  isMember: false,
  isLeader: false,
  members: [
    {
      id: "m-1",
      userId: "u-2",
      joinedAt: "2026-01-11T10:00:00Z",
      user: { id: "u-2", firstName: "Toto", lastName: "Exemple" },
    },
    {
      id: "m-2",
      userId: "u-4",
      joinedAt: "2026-01-12T10:00:00Z",
      user: { id: "u-4", firstName: "Titi", lastName: "Exemple" },
    },
  ],
};
const state: { commission: Record<string, unknown> } = { commission: base };

vi.mock("../../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-1", role: "member" } }) }));
vi.mock("../../../services/hooks/useCommissions", () => {
  const mutation = () => ({ mutate: vi.fn(), isPending: false });
  return {
    useCommission: () => ({ data: state.commission, isLoading: false }),
    useMyApplications: () => ({ data: [], isLoading: false }),
    useApplyToCommission: mutation,
    useWithdrawApplication: mutation,
  };
});
vi.mock("../../../services/hooks/useUserAwards", () => ({
  useCommissionAwardWins: () => ({
    data: [{ id: "w-1", awardName: "Prix de la lecture", awardIcon: null, year: 2025, isCoWinner: true }],
  }),
}));

const html = () =>
  render(
    <MemoryRouter initialEntries={["/association/commissions/c-1"]}>
      <Routes>
        <Route path="/association/commissions/:id" element={<CommissionDetail />} />
      </Routes>
    </MemoryRouter>,
  ).container;

describe("CommissionDetail reference render (EM-089)", () => {
  beforeAll(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-05-01T12:00:00Z"));
  });
  afterAll(() => vi.useRealTimers());
  beforeEach(() => (state.commission = base));

  it("page", () => expect(html().innerHTML).toMatchSnapshot());
  it("apply modal with a reason", () => {
    const container = html();
    fireEvent.click(screen.getByRole("button", { name: /Candidater/ }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Je veux participer" } });
    expect(container.innerHTML).toMatchSnapshot();
  });
  it("applications closed in the Espace Bureau: no apply button (EB-010)", () => {
    state.commission = { ...base, applications_open: false };
    html();
    expect(screen.queryByRole("button", { name: /Candidater/ })).toBeNull();
    expect(screen.getByText(/Les candidatures à cette commission sont fermées/)).toBeTruthy();
  });
  it("withdraw modal", () => {
    state.commission = { ...base, myPendingApplication: { id: "a-1", status: "pending" } };
    const container = html();
    fireEvent.click(screen.getByTitle("Retirer la candidature"));
    expect(container.innerHTML).toMatchSnapshot();
  });
});
