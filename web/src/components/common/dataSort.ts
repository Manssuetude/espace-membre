/** Search and sort helpers of DataView. */
export type SortValue = string | number | Date | null | undefined;

/** Lower case, without accents: « Élodie » matches « elodie ». */
export function normalize(text: string): string {
  return text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
}

export function compare(a: SortValue, b: SortValue): number {
  const empty = (value: SortValue) => value === null || value === undefined || value === "";
  if (empty(a) && empty(b)) return 0;
  if (empty(a)) return 1;
  if (empty(b)) return -1;
  if (a instanceof Date && b instanceof Date) return a.getTime() - b.getTime();
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), "fr", { sensitivity: "base", numeric: true });
}
