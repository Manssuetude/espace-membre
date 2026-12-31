import {
  CommissionUserSummary,
  MyCommissionApplication,
  MyCommissionApplicationWithSnakeCaseFallback,
} from "../types/commission";

/**
 * GET /commissions/me/applications sends its keys in snake_case (aliases of the v1 API):
 * read both spellings, so a screen never misses an application.
 */
export const normalizeMyApplication = (app: MyCommissionApplicationWithSnakeCaseFallback): MyCommissionApplication => {
  const raw = app as MyCommissionApplicationWithSnakeCaseFallback & { reviewed_at?: string | null };
  return {
    id: app.id,
    commissionId: app.commissionId || app.commission_id || "",
    commissionName: app.commissionName || app.commission_name || "",
    reason: app.reason,
    status: app.status,
    createdAt: app.createdAt || app.created_at || "",
    reviewedAt: app.reviewedAt ?? raw.reviewed_at ?? null,
    rejectionReason: app.rejectionReason ?? app.rejection_reason ?? null,
  };
};

const applicationsTo = (
  applications: MyCommissionApplicationWithSnakeCaseFallback[] | undefined,
  commissionId: string,
): MyCommissionApplication[] =>
  (applications || []).map(normalizeMyApplication).filter((app) => app.commissionId === commissionId);

/** The member's pending application to a commission, or null. */
export const pendingApplication = (
  applications: MyCommissionApplicationWithSnakeCaseFallback[] | undefined,
  commissionId: string,
): MyCommissionApplication | null =>
  applicationsTo(applications, commissionId).find((app) => app.status === "pending") ?? null;

/**
 * EM-015: the member's last application to a commission, if it was rejected by the
 * Espace Bureau. A pending or approved application, or none, gives null: the member then
 * sees « Candidature en cours », « Membre » or the plain « Candidater ».
 */
export const lastRejectedApplication = (
  applications: MyCommissionApplicationWithSnakeCaseFallback[] | undefined,
  commissionId: string,
): MyCommissionApplication | null => {
  const mine = applicationsTo(applications, commissionId);
  if (mine.length === 0) return null;
  const last = mine.reduce((latest, app) => (app.createdAt > latest.createdAt ? app : latest));
  return last.status === "rejected" ? last : null;
};

/** Names of the active leaders (up to two, EB-116), seat 1 first: « Toto Durand et Titi Martin ». */
type LeaderEntry = CommissionUserSummary & { first_name?: string; last_name?: string };

export const leaderNames = (commission: { leaders?: LeaderEntry[] }): string =>
  (commission.leaders ?? [])
    .map((leader) =>
      `${leader.firstName || leader.first_name || ""} ${leader.lastName || leader.last_name || ""}`.trim(),
    )
    .filter(Boolean)
    .join(" et ");
