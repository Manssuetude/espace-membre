import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Checkbox, Select, TextArea, TextField } from "./Field";

describe("form fields", () => {
  it("links the label, and the hint while there is no error", () => {
    render(<TextField label="Adresse mail" hint="Celle de votre compte" />);
    const input = screen.getByLabelText("Adresse mail");
    expect(input).toHaveAccessibleDescription("Celle de votre compte");
    expect(input).not.toHaveAttribute("aria-invalid");
  });

  it("an error replaces the hint, is linked and marks the field invalid", () => {
    render(<TextField label="Adresse mail" hint="Celle de votre compte" error="Adresse invalide" />);
    const input = screen.getByLabelText("Adresse mail");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription("Adresse invalide");
    expect(screen.queryByText("Celle de votre compte")).not.toBeInTheDocument();
  });

  it("required adds the attribute, the star is hidden from screen readers", () => {
    render(<TextField label="Nom" required />);
    expect(screen.getByRole("textbox", { name: "Nom" })).toBeRequired();
  });

  it("text area, select and checkbox follow the same rules", async () => {
    render(
      <>
        <TextArea label="Message" error="Trop court" />
        <Select
          label="Statut"
          placeholder="Tous"
          options={[
            { value: "active", label: "Actif" },
            { value: "suspended", label: "Suspendu" },
          ]}
        />
        <Checkbox label="J'accepte" error="Obligatoire" />
      </>,
    );
    expect(screen.getByLabelText("Message")).toHaveAccessibleDescription("Trop court");
    const select = screen.getByLabelText("Statut");
    await userEvent.selectOptions(select, "suspended");
    expect(select).toHaveValue("suspended");
    const checkbox = screen.getByRole("checkbox", { name: "J'accepte" });
    await userEvent.click(screen.getByText("J'accepte"));
    expect(checkbox).toBeChecked();
    expect(checkbox).toHaveAccessibleDescription("Obligatoire");
  });

  it("two fields with the same label get different ids", () => {
    render(
      <>
        <TextField label="Nom" />
        <TextField label="Nom" />
      </>,
    );
    const [first, second] = screen.getAllByLabelText("Nom");
    expect(first.id).not.toBe(second.id);
  });
});
