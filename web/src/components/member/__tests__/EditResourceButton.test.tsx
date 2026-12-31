// EM-021: a member whose commission holds the capability edits a resource from its card
// (title, description, and the link except for an uploaded file); nobody else sees the button.
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import EditResourceButton, { EditableResource } from "../EditResourceButton";

const mutate = vi.hoisted(() => vi.fn());
vi.mock("../../../services/hooks/useResources", () => ({
  useUpdateResource: () => ({ mutate, isPending: false }),
}));

const publisher = { canPublishResources: true, canPublishMinutes: false };
const link: EditableResource = {
  id: "r-1",
  kind: "session_resource",
  resourceType: "link",
  title: "Article",
  description: "Pour préparer la séance",
  link: "https://example.com/article",
};

describe("EditResourceButton", () => {
  beforeEach(() => mutate.mockClear());

  it("is hidden without the capability of the kind", () => {
    const { container } = render(<EditResourceButton resource={{ ...link, kind: "minutes" }} rights={publisher} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("sends the title, the description and the link", () => {
    render(<EditResourceButton resource={link} rights={publisher} />);
    fireEvent.click(screen.getByRole("button", { name: /Modifier/ }));
    fireEvent.change(screen.getByLabelText(/Titre/), { target: { value: "  Article relu  " } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutate).toHaveBeenCalledWith(
      {
        id: "r-1",
        data: { title: "Article relu", description: "Pour préparer la séance", link: "https://example.com/article" },
      },
      expect.anything(),
    );
  });

  it("does not edit the link of an uploaded file and refuses an empty title", () => {
    render(<EditResourceButton resource={{ ...link, resourceType: "file" }} rights={publisher} />);
    fireEvent.click(screen.getByRole("button", { name: /Modifier/ }));
    expect(screen.queryByLabelText(/Lien/)).toBeNull();
    fireEvent.change(screen.getByLabelText(/Titre/), { target: { value: " " } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutate).not.toHaveBeenCalled();
    expect(screen.getByText("Le titre est obligatoire")).toBeInTheDocument();
  });
});
