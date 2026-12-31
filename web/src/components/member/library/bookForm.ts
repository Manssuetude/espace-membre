// Shared by the books tab and its forms (EM-087).
import { LibraryBook, LibraryBookCategory, LibraryBookRequest } from "../../../types/bibliotheque";

export const LANGUAGE_OPTIONS = [
  { value: "FR", label: "Français (FR)" },
  { value: "EN", label: "English (EN)" },
  { value: "AR", label: "العربية (AR)" },
  { value: "ES", label: "Español (ES)" },
  { value: "DE", label: "Deutsch (DE)" },
  { value: "IT", label: "Italiano (IT)" },
  { value: "PT", label: "Português (PT)" },
  { value: "OTHER", label: "Autre" },
];

export interface BookFormState {
  title: string;
  author: string;
  category: LibraryBookCategory | "";
  description: string;
  language: string;
  defaultLoanDays: number;
  pageCount: number | "";
  image: File | null;
}

export interface LibraryBooksTabProps {
  books: LibraryBook[];
  myBooks: LibraryBook[];
  loadingBooks: boolean;
  loadingMyBooks: boolean;
  isAdmin: boolean;
  currentUserId?: string;
  bookSearch: string;
  bookCategory: LibraryBookCategory | "";
  showOnlyAvailable: boolean;
  showBookCreateForm: boolean;
  showBookEditForm: boolean;
  selectedRequestsBookId: string | null;
  selectedBookRequests: LibraryBookRequest[];
  loadingBookRequests: boolean;
  newBookForm: BookFormState;
  editBookForm: BookFormState;
  dueDaysByRequest: Record<string, number>;
  statusColorMap: Record<string, string>;
  getStatusLabel: (status: string) => string;
  formatDate: (value?: string | null) => string;
  getOfferCountdown: (offerExpiresAt?: string | null) => string | null;
  onBookSearchChange: (value: string) => void;
  onBookCategoryChange: (value: LibraryBookCategory | "") => void;
  onToggleOnlyAvailable: () => void;
  onToggleCreateForm: () => void;
  onNewBookFieldChange: (field: keyof BookFormState, value: string | number | File | null) => void;
  onEditBookFieldChange: (field: keyof BookFormState, value: string | number | File | null) => void;
  onCreateBook: () => void;
  onOpenEditBook: (book: LibraryBook) => void;
  onUpdateBook: () => void;
  onCancelEditBook: () => void;
  onToggleBookRequests: (bookId: string) => void;
  onToggleBookAvailability: (book: LibraryBook) => void;
  onDeleteBook: (bookId: string) => void;
  onAcceptRequest: (requestId: string) => void;
  onCancelRequest: (requestId: string) => void;
  onExpireRequest: (requestId: string) => void;
  onDueDaysChange: (requestId: string, days: number) => void;
  onCreateLoan: (request: LibraryBookRequest, dueDays: number) => void;
}
