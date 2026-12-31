// EM-023: a guest whose session is over gives their opinion on a page of its own.
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import GuestRating from "../GuestRating";

const auth = { current: { user: null as object | null, isLoading: false, logout: vi.fn() } };
const mutate = vi.fn((_vars: unknown, options?: { onSuccess?: () => void }) => options?.onSuccess?.());

vi.mock("../../../contexts/AuthContext", () => ({ useAuth: () => auth.current }));
vi.mock("../../../services/hooks/useSessions", () => ({
  useRateSession: () => ({ mutate, isPending: false }),
}));

const renderAt = (state?: object) =>
  render(
    <MemoryRouter initialEntries={[{ pathname: "/avis/s-1", state }]}>
      <Routes>
        <Route path="/avis/:sessionId" element={<GuestRating />} />
        <Route path="/auth/login" element={<p>Connexion</p>} />
      </Routes>
    </MemoryRouter>,
  );

describe("GuestRating page (EM-023)", () => {
  it("sends a guest without a token to the login", () => {
    auth.current = { ...auth.current, user: null };
    renderAt();
    expect(screen.getByText("Connexion")).toBeInTheDocument();
  });

  it("lets the guest rate the session, then thanks them", () => {
    auth.current = { ...auth.current, user: { id: "g-1", role: "guest" } };
    renderAt({ title: "Séance de test" });
    expect(screen.getByText("Séance de test")).toBeInTheDocument();
    fireEvent.click(document.querySelectorAll(".fa-star.text-4xl")[3]);
    fireEvent.click(screen.getByRole("button", { name: /envoyer|noter|valider/i }));
    expect(mutate).toHaveBeenCalledWith(
      { sessionId: "s-1", data: { rating: 4, comment: undefined } },
      expect.anything(),
    );
    expect(screen.getByText(/Merci pour votre avis/)).toBeInTheDocument();
  });
});
