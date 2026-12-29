import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { TabPanel, Tabs } from "./Tabs";

const tabs = [
  { value: "infos", label: "Infos" },
  { value: "seances", label: "Séances" },
  { value: "archives", label: "Archives", disabled: true },
  { value: "avis", label: "Avis" },
];

function Demo() {
  const [value, setValue] = useState("infos");
  return (
    <>
      <Tabs id="fiche" label="Fiche" tabs={tabs} value={value} onChange={setValue} />
      <TabPanel id="fiche" value={value}>
        Panneau {value}
      </TabPanel>
    </>
  );
}

describe("Tabs", () => {
  it("one tab selected, linked to its panel", () => {
    render(<Demo />);
    const selected = screen.getByRole("tab", { selected: true });
    expect(selected).toHaveTextContent("Infos");
    expect(screen.getByRole("tabpanel", { name: "Infos" })).toHaveTextContent("Panneau infos");
  });

  it("click changes the tab", async () => {
    render(<Demo />);
    await userEvent.click(screen.getByRole("tab", { name: "Séances" }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Panneau seances");
  });

  it("arrow keys skip disabled tabs and wrap; Home and End", async () => {
    render(<Demo />);
    await userEvent.click(screen.getByRole("tab", { name: "Séances" }));
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Avis" })).toHaveFocus();
    expect(screen.getByRole("tab", { selected: true })).toHaveTextContent("Avis");
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { selected: true })).toHaveTextContent("Infos");
    await userEvent.keyboard("{End}");
    expect(screen.getByRole("tab", { selected: true })).toHaveTextContent("Avis");
    await userEvent.keyboard("{Home}");
    expect(screen.getByRole("tab", { selected: true })).toHaveTextContent("Infos");
  });

  it("only the selected tab is in the Tab order", () => {
    render(<Demo />);
    const inOrder = screen.getAllByRole("tab").filter((tab) => tab.getAttribute("tabindex") === "0");
    expect(inOrder).toHaveLength(1);
  });

  it("scrolls sideways instead of overflowing the screen", () => {
    render(<Demo />);
    expect(screen.getByRole("tablist").className).toContain("overflow-x-auto");
  });
});
