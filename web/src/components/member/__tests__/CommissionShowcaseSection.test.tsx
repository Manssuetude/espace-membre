import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import CommissionShowcaseSection from "../CommissionShowcaseSection";

const showcase = {
  activities: "Nous préparons l'accueil des nouveaux membres.",
  media: [{ title: "Photos de la rentrée", url: "https://drive.google.com/drive/folders/fictif" }],
  objectives: [
    { id: "o2", year: 2027, title: "Organiser deux soirées", status: "open" as const },
    { id: "o1", year: 2026, title: "Accueillir vingt invités", status: "reached" as const },
  ],
};

describe("CommissionShowcaseSection", () => {
  it("shows what the commission does, its Drive links and the objectives of the latest year", () => {
    render(<CommissionShowcaseSection showcase={showcase} />);
    expect(screen.getByText("Ce que fait la commission")).toBeInTheDocument();
    expect(screen.getByText(showcase.activities)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Photos de la rentrée" });
    expect(link).toHaveAttribute("href", showcase.media[0].url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(screen.getByText("Objectifs 2027")).toBeInTheDocument();
    expect(screen.getByText("Organiser deux soirées")).toBeInTheDocument();
    expect(screen.getByText("En cours")).toBeInTheDocument();
    expect(screen.queryByText("Accueillir vingt invités")).not.toBeInTheDocument();
  });

  it("shows nothing for an empty showcase", () => {
    const { container } = render(
      <CommissionShowcaseSection showcase={{ activities: null, media: [], objectives: [] }} />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
