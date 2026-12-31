import { describe, expect, it } from "vitest";
import { MyCommissionApplication } from "../types/commission";
import { lastRejectedApplication, leaderNames, pendingApplication } from "./commissionUtils";

const app = (overrides: Partial<MyCommissionApplication>): MyCommissionApplication => ({
  id: "a1",
  commissionId: "c1",
  commissionName: "Communication",
  reason: "Je souhaite rejoindre la commission.",
  status: "rejected",
  createdAt: "2026-12-01T10:00:00",
  reviewedAt: "2026-12-02T10:00:00",
  rejectionReason: "La commission est au complet cette année.",
  ...overrides,
});

describe("lastRejectedApplication", () => {
  it("gives the rejected application with its reason", () => {
    expect(lastRejectedApplication([app({})], "c1")?.rejectionReason).toBe("La commission est au complet cette année.");
  });

  it("gives nothing once the member applied again", () => {
    const applications = [app({}), app({ id: "a2", status: "pending", createdAt: "2026-12-10T10:00:00" })];
    expect(lastRejectedApplication(applications, "c1")).toBeNull();
  });

  it("ignores the other commissions and an empty list", () => {
    expect(lastRejectedApplication([app({ commissionId: "c2" })], "c1")).toBeNull();
    expect(lastRejectedApplication(undefined, "c1")).toBeNull();
  });

  it("reads the snake_case keys the API sends", () => {
    const fromApi = {
      id: "a1",
      commission_id: "c1",
      commission_name: "Communication",
      reason: "Je souhaite rejoindre la commission.",
      status: "rejected" as const,
      created_at: "2026-12-01T10:00:00",
      rejection_reason: "Pas cette année.",
    };
    const asSent = fromApi as unknown as MyCommissionApplication;
    expect(lastRejectedApplication([asSent], "c1")?.rejectionReason).toBe("Pas cette année.");
    expect(pendingApplication([{ ...asSent, status: "pending" }], "c1")?.id).toBe("a1");
  });
});

describe("leaderNames", () => {
  const commission = (leaders: { id: string; firstName: string; lastName: string }[]) =>
    ({ leaders }) as unknown as Parameters<typeof leaderNames>[0];

  it("joins the two leaders, seat 1 first", () => {
    expect(
      leaderNames(
        commission([
          { id: "u1", firstName: "Toto", lastName: "Durand" },
          { id: "u2", firstName: "Titi", lastName: "Martin" },
        ]),
      ),
    ).toBe("Toto Durand et Titi Martin");
  });

  it("is empty without a leader", () => {
    expect(leaderNames(commission([]))).toBe("");
  });
});
