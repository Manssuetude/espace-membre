import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DataView, type DataColumn } from "./DataView";
import { normalize } from "./dataSort";

interface Person {
  id: string;
  name: string;
  status: "active" | "suspended";
  sessions: number;
  joined: Date | null;
}

// Fictional people only (CLAUDE.md).
const people: Person[] = [
  { id: "1", name: "Toto Exemple", status: "active", sessions: 4, joined: new Date("2024-03-01") },
  { id: "2", name: "Élodie Fictive", status: "suspended", sessions: 12, joined: new Date("2023-09-15") },
  { id: "3", name: "Alain Test", status: "active", sessions: 0, joined: null },
];

const columns: DataColumn<Person>[] = [
  { key: "name", header: "Nom", render: (p) => p.name, sortValue: (p) => p.name, cardTitle: true },
  {
    key: "status",
    header: "Statut",
    render: (p) => (p.status === "active" ? "Actif" : "Suspendu"),
    filter: {
      options: [
        { value: "active", label: "Actif" },
        { value: "suspended", label: "Suspendu" },
      ],
      value: (p) => p.status,
    },
  },
  { key: "sessions", header: "Séances", render: (p) => p.sessions, sortValue: (p) => p.sessions },
  { key: "joined", header: "Arrivée", render: (p) => p.joined?.getFullYear() ?? "—", sortValue: (p) => p.joined },
];

const tableNames = () =>
  within(screen.getByTestId("membres-table"))
    .getAllByRole("row")
    .slice(1)
    .map((row) => within(row).getAllByRole("cell")[0].textContent);

const cardNames = () =>
  within(screen.getByTestId("membres-cards"))
    .getAllByRole("listitem")
    .map((card) => card.querySelector("[data-card-title]")?.textContent);

function renderView(props: Partial<Parameters<typeof DataView<Person>>[0]> = {}) {
  return render(
    <DataView
      id="membres"
      caption="Membres"
      rows={people}
      columns={columns}
      getRowId={(p) => p.id}
      searchText={(p) => p.name}
      {...props}
    />,
  );
}

describe("DataView", () => {
  it("shows the same rows as a table and as cards", () => {
    renderView();
    expect(tableNames()).toEqual(["Toto Exemple", "Élodie Fictive", "Alain Test"]);
    expect(cardNames()).toEqual(["Toto Exemple", "Élodie Fictive", "Alain Test"]);
    // Table from md, cards below: the layout switch is in CSS, on the same data.
    const tableClasses = screen.getByTestId("membres-table").parentElement?.className.split(" ");
    expect(tableClasses).toEqual(expect.arrayContaining(["hidden", "md:block"]));
    expect(screen.getByTestId("membres-cards").className).toContain("md:hidden");
  });

  it("sorts by a header, then reverses; aria-sort follows", async () => {
    renderView();
    const header = within(screen.getByTestId("membres-table")).getByRole("button", { name: /Séances/ });
    await userEvent.click(header);
    expect(tableNames()).toEqual(["Alain Test", "Toto Exemple", "Élodie Fictive"]);
    expect(header.closest("th")).toHaveAttribute("aria-sort", "ascending");
    await userEvent.click(header);
    expect(tableNames()).toEqual(["Élodie Fictive", "Toto Exemple", "Alain Test"]);
    expect(header.closest("th")).toHaveAttribute("aria-sort", "descending");
  });

  it("sorts text the French way and dates with empty values last", async () => {
    renderView({ initialSort: { key: "name", direction: "asc" } });
    expect(tableNames()).toEqual(["Alain Test", "Élodie Fictive", "Toto Exemple"]);
    await userEvent.click(within(screen.getByTestId("membres-table")).getByRole("button", { name: /Arrivée/ }));
    expect(tableNames()).toEqual(["Élodie Fictive", "Toto Exemple", "Alain Test"]);
  });

  it("the phone sort list sorts the cards", async () => {
    renderView();
    await userEvent.selectOptions(screen.getByLabelText("Trier par"), "sessions:desc");
    expect(cardNames()).toEqual(["Élodie Fictive", "Toto Exemple", "Alain Test"]);
  });

  it("search ignores case and accents", async () => {
    renderView();
    await userEvent.type(screen.getByLabelText("Rechercher"), "elodie");
    expect(tableNames()).toEqual(["Élodie Fictive"]);
    expect(cardNames()).toEqual(["Élodie Fictive"]);
    expect(screen.getByText("1 résultat")).toBeInTheDocument();
  });

  it("filters by column, and says when nothing is left", async () => {
    renderView();
    await userEvent.selectOptions(screen.getByLabelText("Statut"), "suspended");
    expect(tableNames()).toEqual(["Élodie Fictive"]);
    await userEvent.type(screen.getByLabelText("Rechercher"), "toto");
    expect(screen.getByText("Aucun résultat")).toBeInTheDocument();
    expect(screen.getByText("0 résultat")).toBeInTheDocument();
  });

  it("row click works from the table and from a card", async () => {
    const onRowClick = vi.fn();
    renderView({ onRowClick });
    await userEvent.click(within(screen.getByTestId("membres-table")).getByText("Alain Test"));
    await userEvent.click(within(screen.getByTestId("membres-cards")).getAllByRole("button")[0]);
    expect(onRowClick.mock.calls.map(([p]) => p.id)).toEqual(["3", "1"]);
  });

  it("loading, error and empty states", async () => {
    const onRetry = vi.fn();
    const { rerender } = renderView({ loading: true });
    expect(screen.getByRole("status")).toHaveTextContent("Chargement");
    rerender(
      <DataView
        id="membres"
        caption="Membres"
        rows={people}
        columns={columns}
        getRowId={(p) => p.id}
        error="Réseau indisponible"
        onRetry={onRetry}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Réseau indisponible");
    await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(onRetry).toHaveBeenCalledOnce();
    rerender(
      <DataView
        id="membres"
        caption="Membres"
        rows={[]}
        columns={columns}
        getRowId={(p) => p.id}
        empty={{ title: "Aucun membre" }}
      />,
    );
    expect(screen.getByText("Aucun membre")).toBeInTheDocument();
  });
});

describe("normalize", () => {
  it("removes accents and case", () => {
    expect(normalize("  Élodie ÇA ")).toBe("elodie ca");
  });
});
