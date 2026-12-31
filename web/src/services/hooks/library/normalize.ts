// Shapes of the library lists (EM-087).
export const normalizeCollection = <T>(payload: T[] | { data?: T[] } | undefined | null): T[] => {
  if (!payload) return [];
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload.data)) return payload.data;
  return [];
};

export const normalizePaginated = <T>(
  payload: { data?: T[]; total?: number; page?: number; limit?: number; totalPages?: number } | T[] | undefined | null,
) => {
  if (!payload) return { data: [] as T[], total: 0, page: 1, limit: 0, totalPages: 0 };
  if (Array.isArray(payload)) {
    return { data: payload, total: payload.length, page: 1, limit: payload.length, totalPages: 1 };
  }
  return {
    data: Array.isArray(payload.data) ? payload.data : ([] as T[]),
    total: payload.total || 0,
    page: payload.page || 1,
    limit: payload.limit || 0,
    totalPages: payload.totalPages || 0,
  };
};
