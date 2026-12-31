// EM-021: the publish button only shows to a member whose commission holds a capability.
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Ressources from "./Ressources";

const rights = { current: { canPublishResources: false, canPublishMinutes: false } };

vi.mock("../../services/hooks/useResources", () => ({
  useResourcePublicationRights: () => ({ data: rights.current }),
}));
vi.mock("../../components/member/NextSessionResources", () => ({ default: () => null }));
vi.mock("../../components/member/PastSessionResources", () => ({ default: () => null }));
vi.mock("../../components/member/PublishResourceModal", () => ({ default: () => null }));

describe("Ressources page (EM-021)", () => {
  it("has no publish button for a member without capability", () => {
    rights.current = { canPublishResources: false, canPublishMinutes: false };
    render(<Ressources />);
    expect(screen.queryByText("Publier une ressource")).not.toBeInTheDocument();
  });

  it("shows the button to a member of a publishing commission", () => {
    rights.current = { canPublishResources: true, canPublishMinutes: false };
    render(<Ressources />);
    expect(screen.getByText("Publier une ressource")).toBeInTheDocument();
  });
});
