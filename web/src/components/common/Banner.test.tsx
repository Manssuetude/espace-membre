import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Badge } from "./Badge";
import { Banner } from "./Banner";

describe("Banner", () => {
  it("announces errors and warnings at once, information politely", () => {
    render(
      <>
        <Banner tone="danger" title="Erreur" />
        <Banner tone="info" title="Info" />
      </>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Erreur");
    expect(screen.getByRole("status")).toHaveTextContent("Info");
  });

  it("has a close button only when it can be dismissed", async () => {
    const onDismiss = vi.fn();
    const { rerender } = render(<Banner title="Info" />);
    expect(screen.queryByRole("button", { name: "Fermer" })).not.toBeInTheDocument();
    rerender(<Banner title="Info" onDismiss={onDismiss} />);
    await userEvent.click(screen.getByRole("button", { name: "Fermer" }));
    expect(onDismiss).toHaveBeenCalledOnce();
  });
});

describe("Badge", () => {
  it("shows its text and icon", () => {
    render(<Badge icon={<span data-testid="icone" />}>Actif</Badge>);
    expect(screen.getByText("Actif")).toBeInTheDocument();
    expect(screen.getByTestId("icone")).toBeInTheDocument();
  });
});
