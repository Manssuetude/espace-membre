// EM-089: reference render of the Awards page in its nomination and vote phases, frozen
// before the split of its cards.
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import Awards from "../Awards";
import { AwardCategory, AwardSettings } from "../../../types/award";

const category = (fields: Partial<AwardCategory>): AwardCategory =>
  ({
    id: "cat",
    editionYear: 2026,
    name: "Prix",
    description: null,
    icon: "🏆",
    targetType: "member",
    status: "nominations_open",
    nominationsOpen: true,
    orderIndex: 1,
    myNominations: [],
    myVote: null,
    candidates: null,
    finalists: null,
    winners: null,
    isCoWinner: false,
    ceremonyOrder: 1,
    nominationCount: 0,
    resultsPublishedAt: null,
    revealed: true,
    revealAt: null,
    revealNumber: null,
    isNew: false,
    ...fields,
  }) as AwardCategory;

const finalists = [
  { id: "u-2", name: "Toto Exemple" },
  { id: "u-3", name: "Titi Exemple" },
] as AwardCategory["finalists"];
const nominationCategories = [
  category({
    id: "m-1",
    name: "Prix de l'engagement",
    description: "Le plus engagé",
    myNominations: [
      { nominatedUserId: "u-2", nominatedCommissionId: null, name: "Toto Exemple" },
    ] as AwardCategory["myNominations"],
  }),
  category({ id: "m-2", name: "Prix de la bonne humeur", orderIndex: 2 }),
  category({ id: "c-1", name: "Prix de la commission", targetType: "commission", orderIndex: 3 }),
];
const voteCategories = [
  category({ id: "v-1", name: "Prix de l'engagement", status: "vote_open", finalists }),
  category({
    id: "v-2",
    name: "Prix de la bonne humeur",
    status: "vote_open",
    finalists,
    myVote: "u-3",
    orderIndex: 2,
  }),
];
const window = (phase: "nomination" | "vote"): AwardSettings =>
  ({
    editionYear: 2026,
    teasingStartAt: "2026-01-01T00:00:00",
    nominationStartAt: "2026-02-01T00:00:00",
    nominationEndAt: phase === "nomination" ? "2026-06-01T00:00:00" : "2026-03-01T00:00:00",
    voteStartAt: phase === "nomination" ? "2026-06-10T00:00:00" : "2026-04-01T00:00:00",
    voteEndAt: "2026-07-01T00:00:00",
    ceremonySession: null,
    emailMode: "off",
  }) as AwardSettings;
const state: { categories: AwardCategory[]; settings: AwardSettings } = {
  categories: nominationCategories,
  settings: window("nomination"),
};

vi.mock("../../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-1", role: "member" } }) }));
vi.mock("../../../services/hooks/useAwards", () => {
  const mutation = () => ({ mutate: vi.fn(), isPending: false });
  return {
    useAwardCategories: () => ({ data: state.categories, isLoading: false }),
    useAwardSettings: () => ({ data: state.settings }),
    useAwardPalmares: () => ({ data: [] }),
    useIsAwardManager: () => ({ data: false }),
    useNominate: mutation,
    useRemoveNomination: mutation,
    useVoteAward: mutation,
  };
});
vi.mock("../../../services/hooks/useMembers", () => ({
  useMembers: () => ({
    data: {
      data: [
        { id: "u-1", name: "Moi Même", role: "member" },
        { id: "u-2", name: "Toto Exemple", role: "member" },
        { id: "u-3", name: "Titi Exemple", role: "member" },
        { id: "u-9", name: "Invité Exemple", role: "guest" },
      ],
    },
  }),
}));
vi.mock("../../../services/hooks/useCommissions", () => ({
  useCommissions: () => ({
    data: {
      data: [
        { id: "k-2", name: "Commission Lecture" },
        { id: "k-1", name: "Commission Cinéma" },
      ],
    },
  }),
}));

const html = () =>
  render(
    <MemoryRouter>
      <Awards />
    </MemoryRouter>,
  ).container;

describe("Awards reference render (EM-089)", () => {
  beforeAll(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-05-01T12:00:00Z"));
  });
  afterAll(() => vi.useRealTimers());
  beforeEach(() => Object.assign(state, { categories: nominationCategories, settings: window("nomination") }));

  it("nomination phase", () => expect(html().innerHTML).toMatchSnapshot());
  it("vote phase", () => {
    Object.assign(state, { categories: voteCategories, settings: window("vote") });
    expect(html().innerHTML).toMatchSnapshot();
  });
  it("vote phase, candidate chosen", () => {
    Object.assign(state, { categories: voteCategories, settings: window("vote") });
    const container = html();
    fireEvent.click(screen.getByRole("radio", { name: "Toto Exemple" }));
    expect(container.innerHTML).toMatchSnapshot();
  });
  it("vote phase, confirmation", () => {
    Object.assign(state, { categories: voteCategories, settings: window("vote") });
    const container = html();
    fireEvent.click(screen.getByRole("radio", { name: "Toto Exemple" }));
    fireEvent.click(screen.getByRole("button", { name: "Valider mon vote" }));
    expect(container.innerHTML).toMatchSnapshot();
  });
});
