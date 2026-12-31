// Fixed library data for the reference renders of EM-087 (fictitious members only).
import { LibraryBook, LibraryBookRequest, LibraryUserSummary } from "../../../../types/bibliotheque";

export const OWNER_ID = "u-owner";
export const READER_ID = "u-reader";

const owner = { id: OWNER_ID, firstName: "Toto", lastName: "Exemple", email: "toto@example.com" };
const reader = { id: READER_ID, firstName: "Titi", lastName: "Exemple", email: "titi@example.com" };
const waiting: LibraryUserSummary = { id: "u-waiting", name: "Tata Exemple" };

export const book: LibraryBook = {
  id: "b-1",
  ownerId: OWNER_ID,
  title: "Les Essais",
  author: "Montaigne",
  description: "Trois livres d'essais sur la condition humaine, l'amitié et l'éducation.",
  comment: "Annoté au crayon",
  category: "philosophy",
  pageCount: 900,
  language: "FR",
  condition: "good",
  imageUrl: "/uploads/essais.jpg",
  availabilityMode: "from_date",
  availableFrom: "2027-01-10T09:00:00Z",
  status: "available",
  defaultLoanDays: 21,
  isAvailableNow: true,
  createdAt: "2026-12-01T10:00:00Z",
  updatedAt: "2026-12-02T10:00:00Z",
  owner,
};

export const otherBook: LibraryBook = {
  ...book,
  id: "b-2",
  ownerId: READER_ID,
  title: "Candide",
  author: "Voltaire",
  description: null,
  comment: null,
  category: null,
  pageCount: null,
  condition: null,
  imageUrl: "https://cdn.example.com/candide.jpg",
  availabilityMode: "paused",
  availableFrom: null,
  status: "loaned",
  isAvailableNow: false,
  owner: reader,
};

const request = (
  id: string,
  status: LibraryBookRequest["status"],
  who: LibraryUserSummary,
  extra = {},
): LibraryBookRequest => ({
  id,
  bookId: book.id,
  requesterId: who.id,
  borrowerId: who.id,
  ownerId: OWNER_ID,
  status,
  createdAt: `2026-12-0${id.slice(-1)}T08:00:00Z`,
  updatedAt: `2026-12-0${id.slice(-1)}T08:00:00Z`,
  requester: who,
  borrower: who,
  owner,
  ...extra,
});

export const requests: LibraryBookRequest[] = [
  request("r-3", "queued", waiting),
  request("r-1", "accepted", reader, { acceptedAt: "2026-12-01T09:00:00Z" }),
  request("r-2", "offered", waiting, { offerExpiresAt: "2026-12-31T20:30:00Z" }),
  request("r-4", "cancelled", reader, { cancelledAt: "2026-12-04T09:00:00Z" }),
];

export const NOW = new Date("2026-12-31T12:00:00Z");
