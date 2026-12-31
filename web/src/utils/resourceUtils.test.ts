import { describe, expect, it } from "vitest";
import { canEditResource } from "./resourceUtils";

describe("canEditResource (EM-021)", () => {
  const resources = { canPublishResources: true, canPublishMinutes: false };
  it("follows the capability of the kind", () => {
    expect(canEditResource("session_resource", resources)).toBe(true);
    expect(canEditResource(undefined, resources)).toBe(true);
    expect(canEditResource("minutes", resources)).toBe(false);
    expect(canEditResource("minutes", { canPublishResources: false, canPublishMinutes: true })).toBe(true);
  });
  it("is false without rights", () => {
    expect(canEditResource("session_resource", undefined)).toBe(false);
  });
});
