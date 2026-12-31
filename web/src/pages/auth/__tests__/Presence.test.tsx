// EM-017: the page opened by the attendance QR.
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Presence from "../Presence";

type Options = { onSuccess?: (r: unknown) => void; onError?: (e: unknown) => void };
const auth = { current: { user: null as object | null, isLoading: false } };
const checkMutate = vi.fn();
const scanMutate = vi.fn();

vi.mock("../../../contexts/AuthContext", () => ({ useAuth: () => auth.current }));
vi.mock("../../../services/hooks/useAttendance", () => ({
  useCheckScan: () => ({ mutate: checkMutate }),
  useScanAttendance: () => ({ mutate: scanMutate }),
}));

const renderAt = (url: string) =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/presence" element={<Presence />} />
        <Route path="/auth/login" element={<p>Connexion</p>} />
      </Routes>
    </MemoryRouter>,
  );

describe("Presence page (EM-017)", () => {
  beforeEach(() => {
    checkMutate.mockReset();
    scanMutate.mockReset();
    sessionStorage.clear();
  });

  it("checks the code before the login, then keeps the token", () => {
    auth.current = { user: null, isLoading: false };
    checkMutate.mockImplementation((_data, options: Options) => options.onSuccess?.({ data: { scanToken: "jeton" } }));
    renderAt("/presence?f=w-1&c=abc");
    expect(checkMutate).toHaveBeenCalledWith({ windowId: "w-1", code: "abc" }, expect.anything());
    expect(sessionStorage.getItem("presenceScanToken")).toBe("jeton");
    expect(screen.getByText("Connexion")).toBeInTheDocument();
  });

  it("records the attendance of a logged-in member", () => {
    auth.current = { user: { id: "u-1" }, isLoading: false };
    scanMutate.mockImplementation((_data, options: Options) =>
      options.onSuccess?.({ data: { sessionId: "s-1", sessionTitle: "Séance de test", alreadyRecorded: false } }),
    );
    renderAt("/presence?f=w-1&c=abc");
    expect(scanMutate).toHaveBeenCalledWith({ windowId: "w-1", code: "abc" }, expect.anything());
    expect(screen.getByText(/Votre présence est enregistrée/)).toBeInTheDocument();
  });

  it("uses the token after the login, and shows the refusal of the API", () => {
    auth.current = { user: { id: "u-1" }, isLoading: false };
    sessionStorage.setItem("presenceScanToken", "jeton");
    scanMutate.mockImplementation((_data, options: Options) => options.onError?.(new Error("Tu n'es pas inscrit(e).")));
    renderAt("/presence");
    expect(scanMutate).toHaveBeenCalledWith({ scanToken: "jeton" }, expect.anything());
    expect(sessionStorage.getItem("presenceScanToken")).toBeNull();
    expect(screen.getByText("Tu n'es pas inscrit(e).")).toBeInTheDocument();
  });
});
