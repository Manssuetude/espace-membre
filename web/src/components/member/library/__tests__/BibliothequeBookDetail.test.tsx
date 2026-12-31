// EM-087: reference render of the book page, frozen before the split of the component.
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import BibliothequeBookDetail from "../../../../pages/member/BibliothequeBookDetail";
import { LibraryBook } from "../../../../types/bibliotheque";
import { NOW, OWNER_ID, READER_ID, book, otherBook, requests } from "./libraryFixtures";

const state: { userId: string; role: string; book: LibraryBook | undefined; loading: boolean } = {
  userId: OWNER_ID,
  role: "member",
  book,
  loading: false,
};

vi.mock("../../../../contexts/AuthContext", () => ({
  useAuth: () => ({ user: { id: state.userId, role: state.role } }),
}));

vi.mock("../../../../services/hooks/useLibrary", () => {
  const mutation = () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), isPending: false });
  return {
    useLibraryBook: () => ({ data: state.book, isLoading: state.loading }),
    useLibraryBookRequests: () => ({ data: requests, isLoading: false }),
    useRequestLibraryBook: mutation,
    useAcceptLibraryRequest: mutation,
    useCancelLibraryRequest: mutation,
    useExpireLibraryRequest: mutation,
    useCreateLibraryLoan: mutation,
    useUpdateLibraryBookAvailability: mutation,
    useUpdateLibraryBook: mutation,
    useDeleteLibraryBook: mutation,
  };
});

const html = () =>
  render(
    <MemoryRouter initialEntries={["/association/bibliotheque/books/b-1"]}>
      <Routes>
        <Route path="/association/bibliotheque/books/:id" element={<BibliothequeBookDetail />} />
      </Routes>
    </MemoryRouter>,
  ).container;

describe("BibliothequeBookDetail reference render (EM-087)", () => {
  beforeAll(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(NOW);
    // Same image URLs whatever the local .env says.
    vi.stubEnv("VITE_BACKEND_URL", "https://api.example.com");
  });
  afterAll(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
  });
  beforeEach(() => Object.assign(state, { userId: OWNER_ID, role: "member", book, loading: false }));

  it("owner view with the queue", () => expect(html().innerHTML).toMatchSnapshot());
  it("owner view with the edit form open", () => {
    const container = html();
    fireEvent.click(screen.getByText("Modifier"));
    expect(container.innerHTML).toMatchSnapshot();
  });
  it("reader view of a paused book", () => {
    Object.assign(state, { userId: READER_ID, book: { ...otherBook, ownerId: OWNER_ID } });
    expect(html().innerHTML).toMatchSnapshot();
  });
  it("admin view", () => {
    Object.assign(state, { userId: "u-admin", role: "admin" });
    expect(html().innerHTML).toMatchSnapshot();
  });
  it("loading and missing book", () => {
    Object.assign(state, { loading: true });
    expect(html().innerHTML).toMatchSnapshot();
    Object.assign(state, { loading: false, book: undefined });
    expect(html().innerHTML).toMatchSnapshot();
  });
});
