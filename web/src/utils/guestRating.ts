// EM-023: during the week after their session, a guest comes back to one page only,
// the one where they give their opinion. Outside MemberLayout, nothing else is loaded.
export const GUEST_RATING_PREFIX = "/avis/";

export const guestRatingPath = (sessionId: string) => `${GUEST_RATING_PREFIX}${sessionId}`;
