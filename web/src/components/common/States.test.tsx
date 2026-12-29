import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EmptyState, ErrorState, LoadingState } from "./States";

describe("states", () => {
  it("empty state shows its title and action", () => {
    render(<EmptyState title="Aucune séance" action={<button>Créer</button>} />);
    expect(screen.getByText("Aucune séance")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Créer" })).toBeInTheDocument();
  });

  it("loading is announced, as a spinner or a skeleton", () => {
    const { rerender } = render(<LoadingState />);
    expect(screen.getByRole("status")).toHaveTextContent("Chargement…");
    rerender(<LoadingState variant="skeleton" label="Chargement des membres" />);
    expect(screen.getByRole("status", { name: "Chargement des membres" })).toBeInTheDocument();
  });

  it("error is an alert with a retry button", async () => {
    const onRetry = vi.fn();
    render(<ErrorState onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Une erreur est survenue");
    await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
