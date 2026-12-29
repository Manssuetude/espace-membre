import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Button } from "./Button";

describe("Button", () => {
  it("calls onClick", async () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Enregistrer</Button>);
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(onClick).toHaveBeenCalledOnce();
  });

  it("is a plain button by default, never a form submit", () => {
    render(<Button>Annuler</Button>);
    expect(screen.getByRole("button")).toHaveAttribute("type", "button");
  });

  it("while loading, is busy, disabled and does not fire", async () => {
    const onClick = vi.fn();
    render(
      <Button loading onClick={onClick}>
        Enregistrer
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Enregistrer" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    await userEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
  });

  it("keeps a 44 px touch target in both sizes", () => {
    render(
      <>
        <Button>Grand</Button>
        <Button size="sm">Petit</Button>
      </>,
    );
    for (const button of screen.getAllByRole("button")) {
      expect(button.className).toContain("min-h-target");
      expect(button.className).toContain("min-w-target");
    }
  });
});
