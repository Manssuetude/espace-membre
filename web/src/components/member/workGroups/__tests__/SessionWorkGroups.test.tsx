// EM-071: the registrants see the work groups of the session; only the commission that holds
// manage_session_plan has « Gérer les groupes », where a draw is sent with its options.
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SessionWorkGroups from "../SessionWorkGroups";
import { WorkGroup } from "../../../../types/session";

const state = vi.hoisted(() => ({ canManage: false, draw: vi.fn() }));
vi.mock("../../../../services/hooks/useWorkGroups", () => ({
  useWorkGroupPermissions: () => ({ data: state.canManage }),
  useWorkGroupsToManage: () => ({
    isLoading: false,
    data: {
      groups: [],
      isCancelled: false,
      registrants: [
        { id: "u-1", name: "Toto Durand", groupId: null },
        { id: "u-2", name: "Titi Martin", groupId: null },
        { id: "u-3", name: "Tata Petit", groupId: null },
      ],
    },
  }),
  useDrawWorkGroups: () => ({ mutate: state.draw, isPending: false }),
  usePlaceInWorkGroup: () => ({ mutate: vi.fn(), isPending: false }),
  useClearWorkGroups: () => ({ mutate: vi.fn(), isPending: false }),
}));

const groups: WorkGroup[] = [
  {
    id: "g-a",
    name: "Groupe A",
    letter: "A",
    color: "primary",
    members: [
      { id: "u-1", name: "Toto Durand", isLeader: true },
      { id: "u-2", name: "Titi Martin", isLeader: false },
    ],
  },
  { id: "g-b", name: "Groupe B", letter: "B", color: "accent", members: [{ id: "u-3", name: "Tata Petit" }] },
];

describe("SessionWorkGroups", () => {
  beforeEach(() => {
    state.canManage = false;
    state.draw.mockClear();
  });

  it("shows the groups, the leader and the group of the member", () => {
    render(<SessionWorkGroups sessionId="s-1" groups={groups} currentUserId="u-3" />);
    expect(screen.getByText("Groupe A")).toBeInTheDocument();
    expect(screen.getByText("Responsable")).toBeInTheDocument();
    expect(screen.getByText("Votre groupe")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Gérer les groupes" })).not.toBeInTheDocument();
  });

  it("shows nothing without groups to a member who cannot manage them", () => {
    const { container } = render(<SessionWorkGroups sessionId="s-1" groups={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("lets the commission draw the groups with a leader per group", () => {
    state.canManage = true;
    render(<SessionWorkGroups sessionId="s-1" groups={[]} />);
    expect(screen.getByText("Les groupes ne sont pas encore faits.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Gérer les groupes" }));
    fireEvent.change(screen.getByLabelText(/Nombre de groupes/), { target: { value: "3" } });
    fireEvent.click(screen.getByLabelText("Désigner un responsable par groupe"));
    fireEvent.click(screen.getByRole("button", { name: "Tirer au hasard" }));
    expect(state.draw).toHaveBeenCalledWith({ numberOfGroups: 3, withLeaders: true });
  });
});
