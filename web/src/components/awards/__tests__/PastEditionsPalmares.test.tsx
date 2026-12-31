// Awards: the palmarès keeps the past editions, each with its year; the edition in
// progress is shown elsewhere on the page.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import PastEditionsPalmares from "../PastEditionsPalmares";
import { PalmaresCategory } from "../../../types/award";

const prize = (id: string, editionYear: number, winner: string): PalmaresCategory => ({
  id,
  editionYear,
  name: `Prix ${id}`,
  description: null,
  icon: "🏆",
  targetType: "member",
  isCoWinner: false,
  winners: [{ id: `w-${id}`, name: winner }],
});

describe("PastEditionsPalmares", () => {
  it("lists the past editions, the most recent first, without the edition in progress", () => {
    render(
      <PastEditionsPalmares
        prizes={[prize("a", 2027, "Toto Actuel"), prize("b", 2025, "Toto Ancien"), prize("c", 2026, "Toto Récent")]}
        currentYear={2027}
      />,
    );
    const years = screen.getAllByText(/^Palmarès \d{4}$/).map((el) => el.textContent);
    expect(years).toEqual(["Palmarès 2026", "Palmarès 2025"]);
    expect(screen.queryByText("Toto Actuel")).not.toBeInTheDocument();
    expect(screen.getByText("Toto Ancien")).toBeInTheDocument();
  });

  it("shows nothing without a past edition", () => {
    const { container } = render(<PastEditionsPalmares prizes={[prize("a", 2027, "Toto")]} currentYear={2027} />);
    expect(container).toBeEmptyDOMElement();
  });
});
