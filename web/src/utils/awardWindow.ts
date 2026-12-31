// Global Awards windows (nomination, vote) — pure helpers shared by the admin page.

// The API returns naive UTC datetimes (no timezone suffix, e.g. "2026-11-12T17:00:00"):
// read them as UTC, not as local time.
export const parseApiDate = (iso: string | null | undefined): Date | null => {
  if (!iso) return null;
  const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(iso);
  const date = new Date(hasZone ? iso : `${iso}Z`);
  return Number.isNaN(date.getTime()) ? null : date;
};

// "yyyy-MM-ddTHH:mm" in the viewer's local time, for <input type="datetime-local">.
export const toLocalInputValue = (date: Date | null): string => {
  if (!date) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(
    date.getMinutes(),
  )}`;
};

export const splitDuration = (ms: number) => {
  const total = Math.max(0, Math.floor(ms / 1000));
  return {
    days: Math.floor(total / 86400),
    hours: Math.floor((total % 86400) / 3600),
    minutes: Math.floor((total % 3600) / 60),
    seconds: total % 60,
  };
};

// "mer. 12 nov. 2026 à 18h00"
export const formatWindowDate = (date: Date): string => {
  const day = date.toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  const time = date.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }).replace(":", "h");
  return `${day} à ${time}`;
};
