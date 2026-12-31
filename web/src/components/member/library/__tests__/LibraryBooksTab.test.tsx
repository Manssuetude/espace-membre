// EM-087: reference render of the books tab, frozen before the split of the component.
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import LibraryBooksTab from "../LibraryBooksTab";
import { NOW, OWNER_ID, book, otherBook, requests } from "./libraryFixtures";

const form = {
  title: "Le Banquet",
  author: "Platon",
  category: "philosophy" as const,
  description: "Dialogue",
  language: "FR",
  defaultLoanDays: 14,
  pageCount: 120 as const,
  image: null,
};

const noop = () => {};
const baseProps = {
  books: [book, otherBook],
  myBooks: [book],
  loadingBooks: false,
  loadingMyBooks: false,
  isAdmin: false,
  currentUserId: OWNER_ID,
  bookSearch: "essais",
  bookCategory: "philosophy" as const,
  showOnlyAvailable: true,
  showBookCreateForm: true,
  showBookEditForm: true,
  selectedRequestsBookId: book.id,
  selectedBookRequests: requests,
  loadingBookRequests: false,
  newBookForm: form,
  editBookForm: { ...form, title: "Les Essais", category: "" as const, pageCount: "" as const },
  dueDaysByRequest: { "r-1": 10 },
  statusColorMap: { available: "bg-green-100", loaned: "bg-amber-100", queued: "bg-gray-100", accepted: "bg-blue-100" },
  getStatusLabel: (s: string) => `statut:${s}`,
  formatDate: (v?: string | null) => (v ? `date:${v}` : "-"),
  getOfferCountdown: (v?: string | null) => (v ? `compte:${v}` : null),
  onBookSearchChange: noop,
  onBookCategoryChange: noop,
  onToggleOnlyAvailable: noop,
  onToggleCreateForm: noop,
  onNewBookFieldChange: noop,
  onEditBookFieldChange: noop,
  onCreateBook: noop,
  onOpenEditBook: noop,
  onUpdateBook: noop,
  onCancelEditBook: noop,
  onToggleBookRequests: noop,
  onToggleBookAvailability: noop,
  onDeleteBook: noop,
  onAcceptRequest: noop,
  onCancelRequest: noop,
  onExpireRequest: noop,
  onDueDaysChange: noop,
  onCreateLoan: noop,
};

const html = (props: Partial<typeof baseProps>) =>
  render(
    <MemoryRouter>
      <LibraryBooksTab {...baseProps} {...props} />
    </MemoryRouter>,
  ).container.innerHTML;

describe("LibraryBooksTab reference render (EM-087)", () => {
  beforeAll(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(NOW);
    // Same image URLs whatever the local .env says.
    vi.stubEnv("VITE_BACKEND_URL", "https://api.example.com");
  });
  afterAll(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
  });

  it("everything open, as the owner", () => expect(html({})).toMatchSnapshot());
  it("as an admin, forms closed", () =>
    expect(
      html({ isAdmin: true, currentUserId: "u-other", showBookCreateForm: false, showBookEditForm: false }),
    ).toMatchSnapshot());
  it("loading and empty states", () =>
    expect(
      html({
        loadingBooks: true,
        myBooks: [],
        selectedBookRequests: [],
        showBookCreateForm: false,
        showBookEditForm: false,
      }),
    ).toMatchSnapshot());
  it("requests loading, empty catalog", () =>
    expect(html({ books: [], loadingMyBooks: true, loadingBookRequests: true })).toMatchSnapshot());
});
