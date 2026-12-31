// EM-089: reference render of a questionnaire, frozen before the split of its answer fields.
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import QuestionnaireDetail from "../QuestionnaireDetail";
import { QuestionnaireMeResponse } from "../../../types/questionnaire";

const options = (prefix: string) => [
  { id: `${prefix}-2`, label: "Deuxième", value: null, orderIndex: 2 },
  { id: `${prefix}-1`, label: "Première", value: null, orderIndex: 1 },
];
const questionnaire = {
  id: "q-1",
  title: "Bilan de l'année",
  description: "Quelques questions",
  status: "published" as const,
  isAnonymous: false,
  createdAt: "2026-01-01T10:00:00Z",
  updatedAt: "2026-01-01T10:00:00Z",
  questions: [
    {
      id: "s",
      question: "Un choix",
      type: "single_choice" as const,
      required: true,
      orderIndex: 2,
      options: options("s"),
    },
    {
      id: "m",
      question: "Plusieurs choix",
      description: "Autant que vous voulez",
      type: "multiple_choice" as const,
      orderIndex: 1,
      options: options("m"),
    },
    { id: "t", question: "Un texte", type: "text" as const, orderIndex: 3 },
    { id: "r", question: "Une note", type: "rating" as const, orderIndex: 4 },
    { id: "n", question: "Un nombre", type: "number" as const, orderIndex: 5 },
    { id: "d", question: "Une date", type: "date" as const, orderIndex: 6 },
  ],
};
const answered: QuestionnaireMeResponse["response"] = {
  id: "resp-1",
  questionnaireId: "q-1",
  userId: "u-1",
  status: "submitted",
  createdAt: "2026-05-01T10:00:00Z",
  submittedAt: "2026-05-01T10:00:00Z",
  editUntil: "2026-05-02T10:00:00Z",
  answers: [
    { questionId: "s", type: "single_choice", answer: { optionId: "s-1" } },
    { questionId: "m", type: "multiple_choice", answer: { optionIds: ["m-1", "m-2"] } },
    { questionId: "t", type: "text", answer: { text: "Très bien" } },
    { questionId: "r", type: "rating", answer: { rating: 4 } },
    { questionId: "n", type: "number", answer: { number: 12 } },
    { questionId: "d", type: "date", answer: { date: "2026-04-01" } },
  ],
};
const state: { data: QuestionnaireMeResponse } = { data: { questionnaire, response: null } };

vi.mock("../../../services/hooks/useQuestionnaires", () => ({
  useQuestionnaireForMe: () => ({ data: state.data, isLoading: false, error: null }),
  useSaveMyQuestionnaireAnswers: () => ({ mutate: vi.fn(), isPending: false }),
}));

const html = () =>
  render(
    <MemoryRouter initialEntries={["/questionnaires/q-1"]}>
      <Routes>
        <Route path="/questionnaires/:id" element={<QuestionnaireDetail />} />
      </Routes>
    </MemoryRouter>,
  ).container;

describe("QuestionnaireDetail reference render (EM-089)", () => {
  beforeAll(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-05-01T12:00:00Z"));
  });
  afterAll(() => vi.useRealTimers());
  beforeEach(() => (state.data = { questionnaire, response: null }));

  it("empty", () => expect(html().innerHTML).toMatchSnapshot());
  it("filled in by the member", () => {
    const container = html();
    fireEvent.click(screen.getAllByText("Première")[0]);
    fireEvent.click(screen.getAllByText("Deuxième")[0]);
    fireEvent.click(screen.getAllByText("Deuxième")[1]);
    fireEvent.click(screen.getByRole("button", { name: "3" }));
    fireEvent.change(screen.getByPlaceholderText("Votre réponse..."), { target: { value: "Bien" } });
    fireEvent.change(screen.getByPlaceholderText("Entrez un nombre"), { target: { value: "7" } });
    expect(container.innerHTML).toMatchSnapshot();
  });
  it("submitted, still editable", () => {
    state.data = { questionnaire, response: answered };
    expect(html().innerHTML).toMatchSnapshot();
  });
  it("submitted, edit window closed", () => {
    state.data = { questionnaire, response: { ...answered!, editUntil: "2026-05-01T11:00:00Z" } };
    expect(html().innerHTML).toMatchSnapshot();
  });
});
